# Original code: Jelena Mladenovic & Jeremy Frey
# OpenViBE 3.x / Python 3 migration. Run inside Python 3 scripting.
import tkinter as tk


class MyOVBox(OVBox):
    def __init__(self):
        OVBox.__init__(self)
        self.GUImaster = None
        self.lastSentEndTime = 0.0
        self.sentSamples = 0
        self.headerSent = False
        self.closed = False

    def initialize(self):
        self.samplingFrequency = int(self.setting['Sampling frequency'])
        self.epochSampleCount = int(self.setting['Generated epoch sample count'])
        self.minValue = float(self.setting['min value'])
        self.maxValue = float(self.setting['max value'])
        self.windowTitle = self.setting.get('window title') or 'Control channel'
        if self.samplingFrequency <= 0 or self.epochSampleCount <= 0:
            raise ValueError('Sampling frequency and epoch sample count must be positive')
        if self.maxValue < self.minValue:
            raise ValueError('max value must be >= min value')

        # Preserve the original expanded range and 0.001 slider resolution.
        span = self.maxValue - self.minValue
        self.GUImaster = tk.Tk()
        self.GUImaster.title(self.windowTitle)
        self.GUImaster.protocol('WM_DELETE_WINDOW', self.closeGUI)
        self.GUISliderMin = tk.Scale(
            self.GUImaster, label='Value', length=800,
            from_=self.minValue - span / 2, to=self.maxValue + span / 2,
            resolution=0.001, orient=tk.HORIZONTAL, tickinterval=span / 5)
        self.GUISliderMin.pack()
        self.GUISliderMin.set(self.minValue)
        self.GUImaster.update_idletasks()
        self.output[0].append(OVSignalHeader(
            0.0, 0.0, [1, self.epochSampleCount],
            ['Min value'] + [''] * self.epochSampleCount,
            self.samplingFrequency))
        self.headerSent = True

    def closeGUI(self):
        # Keep producing the last slider value until the scenario stops.
        if not self.closed and self.GUImaster is not None:
            self.minValue = float(self.GUISliderMin.get())
            self.closed = True
            self.GUImaster.destroy()
            self.GUImaster = None
            print('mono_gui: window closed; holding last value until scenario stops')

    def process(self):
        if not self.headerSent:
            return
        now = self.getCurrentTime()
        # Finish every elapsed epoch using the previously sampled GUI value.
        # Do not retroactively assign a newly observed value to elapsed epochs.
        while (self.sentSamples + self.epochSampleCount) / self.samplingFrequency <= now:
            start = self.sentSamples / self.samplingFrequency
            self.sentSamples += self.epochSampleCount
            end = self.sentSamples / self.samplingFrequency
            self.output[0].append(OVSignalBuffer(
                start, end, [float(self.minValue)] * self.epochSampleCount))
            self.lastSentEndTime = end
        if not self.closed and self.GUImaster is not None:
            self.GUImaster.update()
            if not self.closed:
                self.minValue = float(self.GUISliderMin.get())

    def uninitialize(self):
        if self.headerSent:
            end = self.lastSentEndTime
            self.output[0].append(OVSignalEnd(end, end))
        if self.GUImaster is not None:
            self.GUImaster.destroy()
            self.GUImaster = None


box = MyOVBox()
