import csv
import math
class Personality:
    def __init__(self,manager):
        self.manager=manager; self.specs={k:v for k,v in manager.cov.items() if k!='cp'}; self.fields=['participant_id',*self.specs]
    def validate(self, values):
        if set(values) != set(self.specs):
            raise ValueError('Missing or unexpected personality variables')

        result = {}

        for name, spec in self.specs.items():
            value = float(values[name])

            if not math.isfinite(value):
                raise ValueError(f'Invalid score: {name}')

            if not spec['min'] <= value <= spec['max']:
                raise ValueError(f'Score outside allowed range: {name}')

            result[name] = value

        return result

    def get(self,pid):
        r=self.manager.record(pid); return self.validate({k:r[k] for k in self.specs})
    def check_editable(self,pid):
        if self.manager.record(pid)['proposed_group']: raise ValueError('Personality locked after randomization')
    def save(self,pid,values,edit=False):
        self.check_editable(pid); r=self.manager.record(pid); values=self.validate(values)
        if bool(any(r[k] for k in self.specs))!=edit: raise ValueError('Incorrect enter/edit operation')
        r.update({k:str(v) for k,v in values.items()}); r.update(cp_session1='',confidence_session1='',calibration_path='',status='REGISTERED'); self.manager.event(pid,'PERSONALITY_EDITED' if edit else 'PERSONALITY_SAVED',values)
    def enter(self, pid, edit=False):
        self.check_editable(pid)

        previous = self.get(pid) if edit else {}
        if not edit and any(self.manager.record(pid)[k] for k in self.specs): raise ValueError('Record already exists; use edit')
        values = {}

        print(f'\nPERSONALITY SCORES: {pid}')

        for name, spec in self.specs.items():
            while True:
                default = (
                    f" (current: {previous[name]})"
                    if name in previous else ''
                )

                raw = input(
                    f"{spec['label']} "
                    f"[{spec['min']}–{spec['max']}]"
                    f"{default}: "
                ).strip()

                if not raw and name in previous:
                    values[name] = previous[name]
                    break

                try:
                    value = float(raw)

                    if (
                        math.isfinite(value)
                        and spec['min'] <= value <= spec['max']
                    ):
                        values[name] = value
                        break

                except ValueError:
                    pass

                print('Invalid score')

        self.save(pid,values,edit); self.manager.save(); print(f'Personality scores saved: {pid}')

    def show(self, pid):
        values = self.get(pid)

        print(f'\nPERSONALITY SCORES: {pid}')

        for name, value in values.items():
            print(f"{self.specs[name]['label']:<25} {value:.2f}")

    def list(self):
        print(','.join(self.fields))
        for r in self.manager.rows:
            if all(r[k] for k in self.specs): print(','.join(r[k] for k in self.fields))
    def export(self):
        print(f'Personality is stored directly in {self.manager.path}')
    def import_csv(self, path):
        records = []
        seen = set()

        with open(path, newline='', encoding='utf-8-sig') as file:
            reader = csv.DictReader(file)

            if (
                len(reader.fieldnames or []) != len(self.fields)
                or set(reader.fieldnames or []) != set(self.fields)
            ):
                raise ValueError('Unexpected CSV columns')

            for row in reader:
                pid = row.pop('participant_id')

                if pid in seen:
                    raise ValueError(f'Duplicate participant: {pid}')

                seen.add(pid)
                records.append((pid, self.validate(row)))

        if not records:
            raise ValueError('CSV contains no personality records')

        for pid,values in records: self.save(pid,values)
        self.manager.save(); print(f'Imported {len(records)} personality records')
