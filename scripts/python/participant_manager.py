#!/usr/bin/env python3
"""Tux3 development participant allocation manager (standard library only)."""
import argparse
import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from personality import Personality

ROOT = Path(__file__).resolve().parents[2]
os.umask(0o077)

def now():
    return datetime.now(timezone.utc).isoformat()

def dump(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)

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

        self.eeg_directory = Path(
            os.environ.get(
                'TUX3_EEG_DIR',
                str(ROOT / 'signals/real-eeg')
            )
        ).resolve()

        self.questionnaire_directory = Path(
            os.environ.get(
                'TUX3_QUESTIONNAIRE_DIR',
                str(ROOT / 'signals/questionnaires')
            )
        ).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory / 'participants.sqlite', timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS participants (
          id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'REGISTERED', scores TEXT,
          calibration_path TEXT, confidence REAL, proposed_group TEXT,
          assigned_group TEXT, proposal TEXT, assigned_at TEXT, override_reason TEXT);
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY, participant_id TEXT NOT NULL REFERENCES participants(id),
          timestamp TEXT NOT NULL, event TEXT NOT NULL, details TEXT);
        CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO metadata VALUES (?,?)', ('protocol_hash',self.digest))
            if self.db.execute("SELECT value FROM metadata WHERE key='protocol_hash'").fetchone()[0] != self.digest:
                raise ValueError('Protocol differs from existing registry; use a separate registry')

    def event(self, pid, event, details=None):
        self.db.execute('INSERT INTO events(participant_id,timestamp,event,details) VALUES (?,?,?,?)', (pid,now(),event,dump(details or {})))

    def get(self, pid):
        row = self.db.execute('SELECT * FROM participants WHERE id=?',(pid,)).fetchone()
        if row is None:
            raise ValueError(f'Unknown participant: {pid}')
        return dict(row)

    def assigned(self):
        return [dict(r) for r in self.db.execute('SELECT * FROM participants WHERE assigned_group IS NOT NULL ORDER BY assigned_at,id')]

    def register(self, pid):
        if not re.fullmatch(r'[A-Za-z0-9_-]+',pid):
            raise ValueError('Invalid participant identifier')
        with self.db:
            self.db.execute('INSERT INTO participants(id,created_at) VALUES (?,?)',(pid,now()))
            for name in ('calibration','experiment'):
                (self.eeg_directory / pid / name).mkdir(parents=True,exist_ok=True)
            self.event(pid,'REGISTERED')
        print(f'Registered {pid}')
        print(f'EEG directory: {self.eeg_directory / pid}')
        print(f'Registry: {self.directory / "participants.sqlite"}')

    def scores(self,pid,path):
        if self.get(pid)['proposed_group'] is not None:
            raise ValueError('Baseline locked after randomization')
        path = Path(path).resolve()
        root = ET.parse(path).getroot()
        cp, confidence = (float(root.findtext(k) or 'nan') for k in ('accuracy','confidence'))
        if not all(math.isfinite(v) and 0 <= v <= 1 for v in (cp,confidence)):
            raise ValueError('Invalid calibration metrics')
        self.db.execute('BEGIN IMMEDIATE')

        with self.db:
            values = {
                'cp': cp,
                **self.personality.get(pid)
            }

            result = self.db.execute(
                "UPDATE participants SET scores=?,confidence=?,"
                "calibration_path=?,status='READY_FOR_ALLOCATION' "
                "WHERE id=? AND proposed_group IS NULL",
                (dump(values),confidence,str(path),pid)
            )

            if result.rowcount != 1:
                raise ValueError('Baseline locked')

            self.event(pid,'BASELINE_SCORES_SAVED',{
                'scores':values,
                'metrics_path':str(path),
                'confidence':confidence
            })

        print(f'CP: {cp:.2%}; voting confidence: {confidence:.2%}')

        for name,spec in self.cov.items():
            if name != 'cp':
                print(f"{spec['label']}: {values[name]:.2f}")

        print('Baseline saved')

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
        self.db.execute('BEGIN IMMEDIATE')
        try:
            current=self.get(pid)
            if current['assigned_group'] is not None:
                self.db.commit(); return current,None,None
            if current['scores'] is None: raise ValueError('Baseline scores missing')
            pending=self.db.execute('SELECT id FROM participants WHERE proposed_group IS NOT NULL AND assigned_group IS NULL AND id!=?',(pid,)).fetchone()
            if pending: raise ValueError(f"Confirm pending assignment for {pending['id']} first")
            rows=self.assigned()
            if current['proposed_group'] is None:
                scores,probs=self.probabilities(rows,current)
                selected=secrets.SystemRandom().choices(self.groups,weights=[probs[g] for g in self.groups],k=1)[0]
                proposal={'group':selected,'imbalance_scores':scores,'probabilities':probs,'protocol_hash':self.digest,'protocol_version':self.protocol['protocol_version'],'timestamp':now(),'baseline_scores':json.loads(current['scores']),'previous_assignments':[{'id':r['id'],'group':r['assigned_group'],'scores':json.loads(r['scores'])} for r in rows]}
                self.db.execute("UPDATE participants SET proposed_group=?,proposal=?,status='AWAITING_APPROVAL' WHERE id=?",(selected,dump(proposal),pid))
                self.event(pid,'RANDOMIZED_PROPOSAL',proposal)
            else:
                proposal=json.loads(current['proposal'])
            self.db.commit()
            return self.get(pid),rows,proposal
        except BaseException:
            self.db.rollback(); raise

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
        with self.db:
            result=self.db.execute("UPDATE participants SET assigned_group=?,assigned_at=?,override_reason=?,status='ALLOCATED' WHERE id=? AND assigned_group IS NULL AND proposed_group=?",(final,now(),reason,pid,selected))
            if result.rowcount!=1: raise ValueError('Assignment already finalized')
            self.event(pid,'MANUAL_OVERRIDE' if reason else 'ALLOCATION_APPROVED',{'proposed_group':selected,'assigned_group':final,'reason':reason})
        print(f'ALLOCATION SAVED: {pid} → Group {final}')

    def status(self,pid,status,reason):
        with self.db:
            row=self.get(pid)
            if row['assigned_group'] is None: raise ValueError('Experimental status requires approved allocation')
            self.db.execute('UPDATE participants SET status=? WHERE id=?',(status,pid))
            self.event(pid,'STATUS_CHANGED',{'previous':row['status'],'status':status,'reason':reason})
        print(f'{pid}: {status}')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',default=str(ROOT/'config/allocation_protocol.json'))
    parser.add_argument('--directory',default=os.environ.get('TUX3_PARTICIPANT_DIR',str(ROOT/'signals/participants')))
    commands=parser.add_subparsers(dest='command',required=True)
    for name in ('register','scores','allocate','status'):
        p=commands.add_parser(name); p.add_argument('participant')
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
                    / 'calibration'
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

        elif args.command=='allocate': manager.allocate(args.participant)
        elif args.command=='status': manager.status(args.participant,args.status,args.reason)
        else:
            rows=manager.assigned(); manager.history(rows); manager.stats(rows,'CURRENT GROUP DISTRIBUTION')
    finally: manager.db.close()

if __name__=='__main__':
    try: main()
    except (KeyboardInterrupt,EOFError):
        print('\nInterrupted. Saved proposals are preserved.'); raise SystemExit(130)
    except (ValueError,KeyError,TypeError,sqlite3.Error,OSError,ET.ParseError) as error:
        print(f'ERROR: {error}'); raise SystemExit(1)
