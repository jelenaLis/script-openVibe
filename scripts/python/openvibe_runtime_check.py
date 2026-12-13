"""Run inside an OpenViBE Python scripting box, not from a terminal.
No input/output connections or custom settings are required.
"""
import sys
import os
import struct
import importlib

class RuntimeCheck(OVBox):
    def __init__(self):
        OVBox.__init__(self)
        self.reported = False

    def initialize(self):
        print('=== OpenViBE Python runtime check ===')
        print('Python: {}'.format(sys.version))
        print('Executable: {}'.format(sys.executable))
        print('Prefix: {}'.format(sys.prefix))
        print('Architecture: {} bit'.format(8 * struct.calcsize('P')))
        print('Working directory: {}'.format(os.getcwd()))
        print('Module paths: {}'.format(sys.path))
        for name in ('OVBox', 'OVSignalHeader', 'OVSignalBuffer',
                     'OVSignalEnd', 'OVStreamedMatrixHeader',
                     'OVStreamedMatrixBuffer', 'OVStimulationHeader',
                     'OVStimulationSet', 'OVStimulationEnd',
                     'OpenViBE_stimulation'):
            print('{}: {}'.format(name, 'OK' if name in globals() else 'MISSING'))
        for name in ('numpy', 'scipy', 'scipy.stats', 'pylsl'):
            try:
                module = importlib.import_module(name)
                print('{}: OK; version={}; file={}'.format(
                    name, getattr(module, '__version__', 'n/a'),
                    getattr(module, '__file__', 'n/a')))
                if name == 'scipy.stats':
                    print('beta.cdf test: {}'.format(module.beta.cdf(0.5, 0.67, 1.33)))
                if name == 'pylsl':
                    print('pylsl resolve_byprop: {}'.format(hasattr(module, 'resolve_byprop')))
                    print('pylsl resolve_stream: {}'.format(hasattr(module, 'resolve_stream')))
            except Exception as exc:
                print('{}: FAIL: {}: {}'.format(name, type(exc).__name__, exc))
        print('Inputs: {}; outputs: {}'.format(len(self.input), len(self.output)))
        for i, buffer in enumerate(self.input):
            print('Input {}: {}; pop: {}'.format(i, type(buffer), getattr(buffer, 'pop', None)))
        print('=== End initialization report ===')

    def process(self):
        if not self.reported:
            print('process() OK; scenario time: {}'.format(self.getCurrentTime()))
            self.reported = True

    def uninitialize(self):
        print('uninitialize() OK')

box = RuntimeCheck()
