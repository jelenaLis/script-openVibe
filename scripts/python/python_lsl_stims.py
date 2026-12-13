# Original code: Jelena Mladenovic & Jeremy Frey
# OpenViBE 3.x / Python 3 migration. Run inside Python 3 scripting.
from decimal import Decimal, InvalidOperation

import sys
from pathlib import Path

# OpenViBE executes scripts without necessarily defining __file__.
script_path = Path(sys._getframe().f_code.co_filename).resolve()

# Locate the repository-local Python dependencies.
repository_root = script_path.parents[2]
dependency_dir = repository_root / ".openvibe-python"

if dependency_dir.is_dir():
    sys.path.insert(0, str(dependency_dir))

from pylsl import StreamInlet, resolve_streams


class MyOVBox(OVBox):
    def __init__(self):
        OVBox.__init__(self)
        self.inlets = []
        self.headerSent = False
        self.lastSentEndTime = 0.0

    def initialize(self):
        self.debug = self.setting['debug'].lower() == 'true'
        self.stream_type = self.setting['Stream type']
        self.stream_name = self.setting['Stream name']
        all_streams = self.setting['Get all streams'].lower() == 'true'
        self.overcomeCheck = self.setting['Overcome code check'].lower() == 'true'
        if self.getClock() <= 0:
            raise ValueError('Clock frequency must be positive')
        print('Looking for LSL streams of type:', self.stream_type)
        # Bounded discovery avoids blocking OpenViBE indefinitely if Tux is absent.
        streams = resolve_streams(wait_time=3.0)
        matches = [s for s in streams if s.type() == self.stream_type
                   and (all_streams or s.name() == self.stream_name)]
        if not all_streams:
            matches = matches[:1]
        if not matches:
            print('ERROR: no matching LSL stream; start the marker sender first.')
            raise RuntimeError('No matching LSL stream: type={!r}, name={!r}'.format(
                self.stream_type, self.stream_name))
        try:
            for stream in matches:
                inlet = StreamInlet(stream, max_buflen=1)
                self.inlets.append(inlet)
                inlet.open_stream(timeout=3.0)
                print('Connected to:', stream.name(), 'channels:', stream.channel_count())
                if stream.nominal_srate() != 0:
                    print('WARNING: expected an irregular-rate marker stream')
        except Exception:
            for inlet in self.inlets:
                inlet.close_stream()
            self.inlets.clear()
            raise
        self.output[0].append(OVStimulationHeader(0.0, 0.0))
        self.headerSent = True

    def markerCode(self, label):
        label = str(label)
        if self.debug:
            print('Got label:', label)
        if label in OpenViBE_stimulation:
            return int(OpenViBE_stimulation[label])
        if self.overcomeCheck:
            # Accept integral numeric codes only, never truncate a fraction.
            try:
                value = Decimal(label)
                if value.is_finite() and value == value.to_integral_value() and 0 <= value < 2**64:
                    return int(value)
            except (InvalidOperation, ValueError, OverflowError):
                pass
        if self.debug:
            print('Unknown or invalid stimulation, ignoring:', label)
        return None

    def process(self):
        if not self.headerSent:
            return
        now = float(self.getCurrentTime())
        # Preserve the original arrival-time mapping (not the LSL source time).
        end = now + 1.0 / self.getClock()
        stimSet = OVStimulationSet(self.lastSentEndTime, end)
        for inlet in self.inlets:
            while True:
                sample, timestamp = inlet.pull_sample(timeout=0.0)
                if sample is None:
                    break
                for label in sample:
                    code = self.markerCode(label)
                    if code is not None:
                        stimSet.append(OVStimulation(code, now, 0.0))
        # Send empty sets as well to advance the stimulation stream.
        self.output[0].append(stimSet)
        self.lastSentEndTime = end

    def uninitialize(self):
        if self.headerSent:
            end = self.lastSentEndTime
            self.output[0].append(OVStimulationEnd(end, end))
        for inlet in self.inlets:
            inlet.close_stream()
        self.inlets.clear()


box = MyOVBox()
