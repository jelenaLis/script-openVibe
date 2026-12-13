"""Centralized personality score management for Tux3."""

import csv
import json
import math
import os
import tempfile


class Personality:

    def __init__(self, manager):
        self.manager = manager
        self.db = manager.db

        self.specs = {
            k: v for k, v in manager.cov.items()
            if k != 'cp'
        }

        self.fields = ['participant_id', *self.specs]

        self.path = (
            manager.questionnaire_directory
            / 'personality.csv'
        )

        with self.db:
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS personality (
                    participant_id TEXT PRIMARY KEY
                        REFERENCES participants(id),
                    scores TEXT NOT NULL
                )
            """)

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

    def get(self, pid):
        self.manager.get(pid)

        row = self.db.execute(
            'SELECT scores FROM personality WHERE participant_id=?',
            (pid,)
        ).fetchone()

        if row is None:
            raise ValueError(f'Personality scores missing for {pid}')

        return self.validate(json.loads(row['scores']))

    def check_editable(self, pid):
        row = self.manager.get(pid)

        if row['proposed_group'] is not None:
            raise ValueError(
                f'{pid}: personality scores locked after randomization'
            )

    def save(self, pid, values, edit=False):
        self.check_editable(pid)
        values = self.validate(values)

        old = self.db.execute(
            'SELECT scores FROM personality WHERE participant_id=?',
            (pid,)
        ).fetchone()

        if old is not None and not edit:
            raise ValueError(f'{pid}: personality record already exists')

        if old is None and edit:
            raise ValueError(f'{pid}: personality record does not exist')

        self.db.execute("""
            INSERT INTO personality(participant_id, scores)
            VALUES (?,?)
            ON CONFLICT(participant_id)
            DO UPDATE SET scores=excluded.scores
        """, (pid, json.dumps(values, sort_keys=True)))

        self.db.execute("""
            UPDATE participants
            SET scores=NULL,
                confidence=NULL,
                calibration_path=NULL,
                status='REGISTERED'
            WHERE id=?
        """, (pid,))

        self.manager.event(
            pid,
            'PERSONALITY_EDITED' if edit else 'PERSONALITY_SAVED',
            {
                'previous': json.loads(old['scores']) if old else None,
                'scores': values
            }
        )

    def enter(self, pid, edit=False):
        self.check_editable(pid)

        existing = self.db.execute(
            'SELECT scores FROM personality WHERE participant_id=?',
            (pid,)
        ).fetchone()

        if existing is not None and not edit:
            raise ValueError('Record already exists; use edit')

        if existing is None and edit:
            raise ValueError('Record does not exist; use enter')

        previous = json.loads(existing['scores']) if existing else {}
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

        self.db.execute('BEGIN IMMEDIATE')

        with self.db:
            self.save(pid, values, edit=edit)

        self.export()

        print(f'Personality scores saved: {pid}')

    def show(self, pid):
        values = self.get(pid)

        print(f'\nPERSONALITY SCORES: {pid}')

        for name, value in values.items():
            print(f"{self.specs[name]['label']:<25} {value:.2f}")

    def rows(self):
        return [
            {
                'participant_id': row['participant_id'],
                **json.loads(row['scores'])
            }
            for row in self.db.execute(
                'SELECT * FROM personality ORDER BY participant_id'
            )
        ]

    def list(self):
        rows = self.rows()

        print('\t'.join(self.fields))

        for row in rows:
            print('\t'.join(str(row[k]) for k in self.fields))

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

        self.db.execute('BEGIN IMMEDIATE')

        with self.db:
            for pid, values in records:
                self.save(pid, values)

        self.export()

        print(f'Imported {len(records)} personality records')

    def export(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)

        # Serialize exports against other database writers.
        self.db.execute('BEGIN IMMEDIATE')

        with self.db:
            temporary = None

            try:
                with tempfile.NamedTemporaryFile(
                    mode='w',
                    newline='',
                    encoding='utf-8',
                    dir=self.path.parent,
                    delete=False
                ) as file:
                    temporary = file.name

                    writer = csv.DictWriter(
                        file, fieldnames=self.fields
                    )

                    writer.writeheader()
                    writer.writerows(self.rows())

                    file.flush()
                    os.fsync(file.fileno())

                os.replace(temporary, self.path)

            finally:
                if temporary and os.path.exists(temporary):
                    os.unlink(temporary)

        print(f'Personality dataset: {self.path}')
