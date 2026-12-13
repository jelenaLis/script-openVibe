"""Deterministic synthetic MI calibration source for OpenViBE 3.6.
Use a Python 3 scripting box with no inputs, Signal output 0 and
Stimulations output 1, clock 64 Hz. Not physiological or participant data.
"""
import numpy as np

FS = 500
CHUNK = 25
TRIAL_SECONDS = 5
N_TRIALS = 40
CHANNELS = ['FC5', 'FC1', 'C3', 'CP5', 'CP1', 'FC2', 'FC6', 'C4', 'CP2', 'CP6']

class SyntheticMISource(OVBox):
    def initialize(self):
        if len(self.input) != 0 or len(self.output) != 2:
            raise ValueError('Expected 0 inputs and 2 outputs (Signal, Stimulations).')
        rng = np.random.default_rng(2026)
        labels = np.repeat([0, 1], N_TRIALS // 2)
        rng.shuffle(labels)
        trial_n = TRIAL_SECONDS * FS
        total_n = (N_TRIALS * TRIAL_SECONDS + 2) * FS
        self.data = rng.normal(0, 3.0, (len(CHANNELS), total_n))
        self.events = []
        codes = OpenViBE_stimulation
        freqs = np.arange(10, 14.01, 0.5)
        weights = np.exp(-0.5 * ((freqs - 12) / 1.2) ** 2)
        t = np.arange(trial_n) / FS
        for i, label in enumerate(labels):
            start = i * trial_n
            stop = start + trial_n
            # Contralateral mu power attenuation: left MI -> C4, right MI -> C3.
            for channel, amplitude in [(2, 12 if label == 0 else 3),
                                       (7, 3 if label == 0 else 12)]:
                phases = rng.uniform(0, 2*np.pi, len(freqs))
                wave = np.sum(weights[:, None] * np.sin(2*np.pi*freqs[:, None]*t + phases[:, None]), axis=0)
                wave /= np.std(wave)
                self.data[channel, start:stop] += amplitude * wave
            onset = start + FS
            self.events.append((onset, codes['OVTK_GDF_Start_Of_Trial']))
            self.events.append((onset + CHUNK, codes['OVTK_GDF_Left' if label == 0 else 'OVTK_GDF_Right']))
        self.events.append((N_TRIALS * TRIAL_SECONDS * FS + FS, codes['OVTK_StimulationId_Train']))
        self.pos = 0
        self.event_index = 0
        self.finished = False
        self.output[0].append(OVSignalHeader(0., 0., [len(CHANNELS), CHUNK], CHANNELS + [''] * CHUNK, FS))
        self.output[1].append(OVStimulationHeader(0., 0.))
        print('Synthetic MI: 40 trials, 20 per class; 500 Hz; discriminative power near 12 Hz.')

    def process(self):
        if self.finished:
            return
        now = self.getCurrentTime()
        while self.pos < self.data.shape[1] and (self.pos + CHUNK) / FS <= now:
            end = self.pos + CHUNK
            t0, t1 = self.pos / FS, end / FS
            self.output[0].append(OVSignalBuffer(t0, t1, self.data[:, self.pos:end].ravel().tolist()))
            stims = OVStimulationSet(t0, t1)
            while self.event_index < len(self.events) and self.events[self.event_index][0] < end:
                sample, code = self.events[self.event_index]
                stims.append(OVStimulation(int(code), sample / FS, 0.))
                self.event_index += 1
            self.output[1].append(stims)
            self.pos = end
        if self.pos == self.data.shape[1]:
            self.finish()
            print('Synthetic MI source complete. Stop the scenario to finalize any GDF writer.')

    def finish(self):
        if not self.finished:
            t = self.pos / FS
            self.output[0].append(OVSignalEnd(t, t))
            self.output[1].append(OVStimulationEnd(t, t))
            self.finished = True

    def uninitialize(self):
        if hasattr(self, 'finished'):
            self.finish()

box = SyntheticMISource()
