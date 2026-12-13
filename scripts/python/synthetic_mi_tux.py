"""Synthetic test EEG driven by Tux Racer stimulations; not participant data."""
import numpy as np
FS, CHUNK = 500, 25
CHANNELS = ['FC5','FC1','C3','CP5','CP1','FC2','FC6','C4','CP2','CP6']

class SyntheticMITux(OVBox):
    def initialize(self):
        self.rng = np.random.default_rng(2026)
        self.pos = 0
        self.state = 'rest'
        self.events = []
        c = OpenViBE_stimulation
        self.left, self.right = c['OVTK_GDF_Left'], c['OVTK_GDF_Right']
        self.rest = {c[k] for k in ('OVTK_GDF_Start_Of_Trial','OVTK_GDF_End_Of_Trial','OVTK_GDF_Up','OVTK_GDF_Down','OVTK_StimulationId_SegmentStart','OVTK_StimulationId_SegmentStop','OVTK_StimulationId_Train') if k in c}
        self.freqs = np.arange(10.,15.)
        self.phases = self.rng.uniform(0,2*np.pi,(10,5))
        self.output[0].append(OVSignalHeader(0.,0.,[10,CHUNK],CHANNELS+['']*CHUNK,FS))
        print('Marker-driven synthetic EEG initialized.')

    def process(self):
        while self.input[0]:
            chunk = self.input[0].pop()
            if isinstance(chunk, OVStimulationSet):
                self.events.extend((s.date,s.identifier) for s in chunk)
        self.events.sort(key=lambda e:e[0])
        # Small buffering delay to accommodate marker delivery.
        now = self.getCurrentTime() - 0.1
        while (self.pos+CHUNK)/FS <= now:
            t = np.arange(self.pos,self.pos+CHUNK)/FS
            data = self.rng.normal(0,3,(10,CHUNK))
            amp = np.full((10,CHUNK),5.)
            for j, ts in enumerate(t):
                while self.events and self.events[0][0] <= ts:
                    _,code = self.events.pop(0)
                    if code == self.left:
                        self.state = 'left'
                        print('Synthetic LEFT MI')
                    elif code == self.right:
                        self.state = 'right'
                        print('Synthetic RIGHT MI')
                    elif code in self.rest:
                        self.state = 'rest'
                amp[2,j] = 3 if self.state == 'right' else 12
                amp[7,j] = 3 if self.state == 'left' else 12
            wave = np.sin(2*np.pi*self.freqs[None,:,None]*t[None,None,:]+self.phases[:,:,None]).sum(axis=1)/np.sqrt(2.5)
            data += amp*wave
            self.output[0].append(OVSignalBuffer(self.pos/FS,(self.pos+CHUNK)/FS,data.ravel().tolist()))
            self.pos += CHUNK

    def uninitialize(self):
        t = self.pos/FS
        self.output[0].append(OVSignalEnd(t,t))

box = SyntheticMITux()
