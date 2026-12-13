#!/usr/bin/env python3
"""Tux3 development participant allocation manager (standard library only)."""
import argparse
import sys
import hashlib
import json
import math
import os
import re
import secrets
import csv
import fcntl
import tempfile
import shutil
from personality import Personality
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.umask(0o077)

def now():
    return datetime.now(timezone.utc).isoformat()

def dump(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)

def read_csv(path, fields=None):
    if not path.exists(): return []
    with path.open(newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if fields is not None and reader.fieldnames != fields: raise ValueError(f'Unexpected columns: {path}')
        rows=list(reader)
        if any(None in r or None in r.values() for r in rows): raise ValueError(f'Malformed CSV: {path}')
        return rows

def write_csv(path,fields,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',newline='',encoding='utf-8',dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        try:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows); f.flush(); os.fsync(f.fileno()); os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)

class Manager:
    def __init__(self, config, directory):
        self.protocol = json.loads(Path(config).read_text())
        self.groups = self.protocol['groups']
        self.cov = self.protocol['covariates']
        self.preferred = float(self.protocol['preferred_probability'])
        self.size_weight = float(self.protocol['group_size_weight'])
        if len(self.groups) < 2 or len(set(self.groups)) != len(self.groups):
            raise ValueError('At least two distinct groups required')
        if not 0.5 <= self.preferred < 1 or not math.isfinite(self.size_weight) or self.size_weight <= 0:
            raise ValueError('Invalid allocation weights or probability')
        if 'cp' not in self.cov or self.cov['cp']['min'] != 0 or self.cov['cp']['max'] != 1:
            raise ValueError('CP must have range 0–1')
        for name, spec in self.cov.items():
            lo, hi, w = (float(spec[k]) for k in ('min','max','weight'))
            if not all(map(math.isfinite, (lo,hi,w))) or hi <= lo or w < 0:
                raise ValueError(f'Invalid covariate: {name}')
        self.digest = hashlib.sha256(dump(self.protocol).encode()).hexdigest()
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / 'participants.csv'
        self.eeg_directory = Path(os.environ.get('TUX3_EEG_DIR', ROOT/'signals/real-eeg')).resolve()
        self.questionnaire_directory = Path(os.environ.get('TUX3_QUESTIONNAIRE_DIR', ROOT/'signals/questionnaires')).resolve()
        self.fields = ['participant_id','created_at','status',*self.cov,'confidence_session1','calibration_path','proposed_group','assigned_group','assigned_at','override_reason','proposal','protocol_hash','history']
        self.fields[self.fields.index('cp')] = 'cp_session1'
        self.lock = (self.directory/'.participants.lock').open('a')
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.rows = read_csv(self.path, self.fields)
        if len({r['participant_id'] for r in self.rows}) != len(self.rows): raise ValueError('Duplicate participant IDs')
        if any(r['protocol_hash'] != self.digest for r in self.rows): raise ValueError('Protocol differs from registry')

    def save(self):
        write_csv(self.path,self.fields,self.rows)

    def record(self,pid):
        for r in self.rows:
            if r['participant_id']==pid: return r
        raise ValueError(f'Unknown participant: {pid}')

    def get(self,pid):
        r=self.record(pid)
        scores={k:float(r['cp_session1' if k=='cp' else k]) for k in self.cov} if r['cp_session1'] else None
        return dict(r,id=pid,scores=dump(scores) if scores is not None else None,confidence=float(r['confidence_session1']) if r['confidence_session1'] else None,proposed_group=r['proposed_group'] or None,assigned_group=r['assigned_group'] or None)

    def assigned(self):
        return sorted([self.get(r['participant_id']) for r in self.rows if r['assigned_group']],key=lambda r:(r['assigned_at'],r['id']))

    def event(self,pid,event,details=None):
        r=self.record(pid); h=json.loads(r['history'] or '[]'); h.append(dict(timestamp=now(),event=event,details=details or {})); r['history']=dump(h)

    def register(self,pid):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',pid): raise ValueError('Invalid participant identifier')
        if any(r['participant_id']==pid for r in self.rows) or (self.eeg_directory/pid).exists(): raise ValueError('Participant already exists')
        for name in ('calibration','experiment'): (self.eeg_directory/pid/'session-01'/name).mkdir(parents=True)
        r=dict.fromkeys(self.fields,''); r.update(participant_id=pid,created_at=now(),status='REGISTERED',protocol_hash=self.digest); self.rows.append(r); self.event(pid,'REGISTERED'); self.save(); print(f'Registered {pid}')

    def scores(self,pid,path):
        r=self.record(pid)
        if r['proposed_group']: raise ValueError('Baseline locked')
        values=self.personality.get(pid)
        root=ET.parse(path).getroot(); cp,confidence=(float(root.findtext(k) or 'nan') for k in ('accuracy','confidence'))
        if not all(math.isfinite(v) and 0<=v<=1 for v in (cp,confidence)): raise ValueError('Invalid calibration metrics')
        r.update(cp_session1=str(cp),confidence_session1=str(confidence),calibration_path=str(Path(path).resolve()),status='READY_FOR_ALLOCATION'); self.event(pid,'BASELINE_SCORES_SAVED',dict(scores=dict(values,cp=cp),confidence=confidence)); self.save(); print(f'CP: {cp:.2%}; voting confidence: {confidence:.2%}')

    def project(self,rows,current,group):
        return rows + [dict(current,assigned_group=group)]

    def imbalance(self,rows):
        # Center range-scaled values at zero to reduce coupling to group size.
        groups = {g:[r for r in rows if r['assigned_group']==g] for g in self.groups}
        target = len(rows)/len(self.groups)
        result = self.size_weight * sum((len(rs)-target)**2 for rs in groups.values())
        for name,spec in self.cov.items():
            sums = [sum((json.loads(r['scores'])[name]-spec['min'])/(spec['max']-spec['min'])-0.5 for r in rs) for rs in groups.values()]
            mean = sum(sums)/len(sums)
            result += spec['weight'] * sum((s-mean)**2 for s in sums)
        return result

    def probabilities(self,rows,current):
        scores = {g:self.imbalance(self.project(rows,current,g)) for g in self.groups}
        best = [g for g in self.groups if math.isclose(scores[g],min(scores.values()),rel_tol=1e-9,abs_tol=1e-12)]
        other = [g for g in self.groups if g not in best]
        # Mix uniform randomization with preference for minimum imbalance.
        # This guarantees best groups always have higher per-group probability.
        if not other:
            probs = {g:1/len(self.groups) for g in self.groups}
        else:
            # Preserve configured 80% total preference when feasible; for
            # many tied best groups use at least their uniform share.
            mass = max(self.preferred, len(best)/len(self.groups) + (1-len(best)/len(self.groups))*0.01)
            probs = {g:mass/len(best) if g in best else (1-mass)/len(other) for g in self.groups}
        return scores,probs

    @staticmethod
    def fmt(name,value):
        return f'{value:.2%}' if name=='cp' else f'{value:.2f}'

    def history(self,rows,current=None):
        print('\nPARTICIPANT HISTORY')
        abbreviations = {
            'cp': 'CP',
            'extraversion': 'EXT',
            'anxiety': 'ANX',
            'independence': 'IND',
            'tough_mindedness': 'TM',
            'self_control': 'SC',
            'competition_enjoyment': 'CE'
        }

        headers = ['ID', 'Group'] + [
            abbreviations.get(k, s['label'])
            for k, s in self.cov.items()
        ] + ['Status']
        table=[]
        for r in rows+([current] if current else []):
            scores=json.loads(r['scores'])
            table.append([r['id'],r['assigned_group'] or 'PENDING']+[self.fmt(k,scores[k]) for k in self.cov]+[r['status']])
        widths=[max(len(h),*(len(row[i]) for row in table)) if table else len(h) for i,h in enumerate(headers)]
        def line(row): return '  '.join(v.ljust(w) for v,w in zip(row,widths))
        print(line(headers)); print('-'*len(line(headers)))
        for row in table: print(line(row))

        print("\nLegend:")
        for k, spec in self.cov.items():
            if k in abbreviations:
                print(f"  {abbreviations[k]} = {spec['label']}")

    def stats(self,rows,title):
        print('\n'+title)
        print(f"{'Characteristic':<30}"+''.join(f'{g:>12}' for g in self.groups))
        groups={g:[r for r in rows if r['assigned_group']==g] for g in self.groups}
        print(f"{'Participants':<30}"+''.join(f'{len(groups[g]):>12}' for g in self.groups))
        for k,spec in self.cov.items():
            vals=[self.fmt(k,statistics.mean(json.loads(r['scores'])[k] for r in groups[g])) if groups[g] else '--' for g in self.groups]
            print(f"{spec['label']:<30}"+''.join(f'{v:>12}' for v in vals))

    def propose(self,pid):
        current=self.get(pid)
        if current['assigned_group']: return current,None,None
        if current['scores'] is None: raise ValueError('Baseline scores missing')
        if any(r['proposed_group'] and not r['assigned_group'] and r['participant_id']!=pid for r in self.rows): raise ValueError('Confirm pending assignment first')
        rows=self.assigned(); r=self.record(pid)
        if not r['proposed_group']:
            scores,probs=self.probabilities(rows,current)
            selected=secrets.SystemRandom().choices(self.groups,weights=[probs[g] for g in self.groups],k=1)[0]
            proposal=dict(group=selected,imbalance_scores=scores,probabilities=probs,protocol_hash=self.digest,protocol_version=self.protocol['protocol_version'],timestamp=now(),baseline_scores=json.loads(current['scores']),previous_group_counts={g:sum(x['assigned_group']==g for x in rows) for g in self.groups})
            r.update(proposed_group=selected,proposal=dump(proposal),status='AWAITING_APPROVAL'); self.event(pid,'RANDOMIZED_PROPOSAL',proposal); self.save()
        return self.get(pid),rows,json.loads(r['proposal'])

    def allocate(self,pid):
        current,rows,proposal=self.propose(pid)
        if proposal is None:
            print(f"{pid} already assigned to Group {current['assigned_group']}."); return
        selected=proposal['group']
        self.history(rows,current)
        print(f"\nCurrent participant: {pid}; voting confidence: {current['confidence']:.2%}")
        self.stats(rows,'CURRENT GROUP DISTRIBUTION')
        print('\nGroup       Imbalance     Probability')
        for g in self.groups:
            print(f"{g:<12}{proposal['imbalance_scores'][g]:>10.4f}{proposal['probabilities'][g]:>15.1%}")
        print(f'\nProposed assignment: GROUP {selected}')
        self.stats(self.project(rows,current,selected),'PROJECTED GROUP DISTRIBUTION')
        final,reason=selected,None
        while True:
            print(f'\n[1] Approve assignment to Group {selected}\n[2] Manually select another group')
            choice=input('Select an option: ').strip()
            if choice=='1': break
            if choice!='2': continue
            final=input(f"Select group [{'/'.join(self.groups)}]: ").strip()
            if final not in self.groups or final==selected:
                final=selected; print('Select a different valid group'); continue
            reason=''
            while not reason: reason=input('Reason for override: ').strip()
            self.stats(self.project(rows,current,final),'PROJECTED DISTRIBUTION AFTER OVERRIDE')
            if input(f'Confirm override to Group {final}? [y/N]: ').strip().lower()=='y': break
            final,reason=selected,None
        r=self.record(pid); r.update(assigned_group=final,assigned_at=now(),override_reason=reason or '',status='ALLOCATED'); self.event(pid,'MANUAL_OVERRIDE' if reason else 'ALLOCATION_APPROVED',dict(proposed_group=selected,assigned_group=final,reason=reason)); self.save(); print(f'ALLOCATION SAVED: {pid} → Group {final}')

    def status(self,pid,status,reason):
        r=self.record(pid)
        if not r['assigned_group']: raise ValueError('Allocation required')
        self.event(pid,'STATUS_CHANGED',dict(previous=r['status'],status=status,reason=reason)); r['status']=status; self.save()

    def session(self,pid,session):
        r=self.record(pid)
        if session<1: raise ValueError('Invalid session')
        if session==1 and (r['cp_session1'] or r['proposed_group']): raise ValueError('Baseline locked')
        if session>1 and (not r['assigned_group'] or r['status'] not in ('ALLOCATED','IN_PROGRESS')): raise ValueError('Active allocation required')
        path=self.eeg_directory/pid/f'session-{session:02d}'
        for name in ('calibration','experiment'): (path/name).mkdir(parents=True,exist_ok=True)
        print(path/'calibration')

    def delete(self,pid):
        r=self.record(pid); path=self.eeg_directory/pid
        files=[]
        for name in ('NASA-TLX.csv','EduFlow.csv'):
            q=self.questionnaire_directory/name
            if q.exists():
                with q.open(newline='',encoding='utf-8-sig') as f: fields=csv.DictReader(f).fieldnames
                if not fields or 'participant_id' not in fields: raise ValueError(f'Missing participant_id: {q}')
                files.append((q,fields,[x for x in read_csv(q,fields) if x['participant_id']!=pid]))
        print(f'Delete {pid} from {self.path}, {path}, and {[str(x[0]) for x in files]}')
        if input(f'Type DELETE {pid} to confirm: ').strip().casefold() != f'DELETE {pid}'.casefold(): return
        for q,fields,rows in files: write_csv(q,fields,rows)
        if path.exists(): shutil.rmtree(path)
        self.rows.remove(r); self.save(); print('Deleted active participant data; check backups and exports separately')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',default=str(ROOT/'config/allocation_protocol.json'))
    parser.add_argument('--directory',default=os.environ.get('TUX3_PARTICIPANT_DIR',str(ROOT/'signals')))
    commands=parser.add_subparsers(dest='command',required=True)
    for name in ('register','scores','allocate','status','delete','session'):
        p=commands.add_parser(name); p.add_argument('participant')
        if name=='session': p.add_argument('session',type=int)
        if name=='scores': p.add_argument('metrics', nargs='?')
        if name=='status':
            p.add_argument('status',choices=['ALLOCATED','IN_PROGRESS','COMPLETED','TECHNICAL_FAILURE','WITHDRAWN'])
            p.add_argument('--reason',required=True)
    commands.add_parser('history')

    personality = commands.add_parser('personality')
    actions = personality.add_subparsers(
        dest='personality_action', required=True
    )

    for action in ('enter','edit','show'):
        sub = actions.add_parser(action)
        sub.add_argument('participant')

    actions.add_parser('list')
    actions.add_parser('export')

    sub = actions.add_parser('import')
    sub.add_argument('filename')
    args=parser.parse_args()
    manager=Manager(args.config,args.directory)
    try:
        manager.personality = Personality(manager)
        if args.command=='register': manager.register(args.participant)
        elif args.command=='scores':
            manager.get(args.participant)

            metrics = args.metrics

            if metrics is None:
                calibration = (
                    manager.eeg_directory
                    / args.participant
                    / 'session-01' / 'calibration'
                )

                required = [
                    calibration / 'concatenated_training_metrics.xml',
                    calibration / 'frequencyBandSelected.cfg',
                    calibration / 'csp-spatial-filter.cfg',
                    calibration / 'motor-imagery-bci-config-classifier.cfg',
                    calibration / 'cross_validation/calibration-completed.txt'
                ]

                missing = [
                    str(path) for path in required
                    if not path.is_file() or path.stat().st_size == 0
                ]

                if missing:
                    raise ValueError(
                        'Calibration incomplete: '
                        + ', '.join(missing)
                    )

                metrics = str(required[0])

            manager.scores(args.participant, metrics)
        elif args.command=='personality':
            module = manager.personality
            action = args.personality_action

            if action == 'enter':
                module.enter(args.participant)
            elif action == 'edit':
                module.enter(args.participant, edit=True)
            elif action == 'show':
                module.show(args.participant)
            elif action == 'list':
                module.list()
            elif action == 'import':
                module.import_csv(args.filename)
            elif action == 'export':
                module.export()

        elif args.command=='delete': manager.delete(args.participant)
        elif args.command=='session': manager.session(args.participant,args.session)
        elif args.command=='allocate': manager.allocate(args.participant)
        elif args.command=='status': manager.status(args.participant,args.status,args.reason)
        else:
            rows=manager.assigned(); manager.history(rows); manager.stats(rows,'CURRENT GROUP DISTRIBUTION')
    finally: manager.lock.close()

if __name__=='__main__':
    try: main()
    except (KeyboardInterrupt,EOFError):
        print('\nInterrupted. Saved proposals are preserved.'); raise SystemExit(130)
    except (ValueError,KeyError,TypeError,OSError,ET.ParseError) as error:
        print(f'ERROR: {error}', file=sys.stderr); raise SystemExit(1)
