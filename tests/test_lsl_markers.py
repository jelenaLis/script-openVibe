"""Standalone test sender for the TuxFlow OpenViBE scenario, not an OVBox."""
from pylsl import StreamInfo, StreamOutlet


def main():
    outlet = StreamOutlet(StreamInfo('Tuxracer', 'Markers', 1, 0, 'string',
                                     'tuxflow-migration-test'))
    markers = {'a': 'OVTK_GDF_Left', 'b': 'OVTK_GDF_Right',
               'u': 'OVTK_GDF_Up', 'd': 'OVTK_GDF_Down',
               'r': 'OVTK_StimulationId_SegmentStart',
               's': 'OVTK_StimulationId_Train'}
    print('Test outlet Tuxracer is ready. Start OpenViBE before sending markers.')
    print('a=A start, u=A stop, b=B start, d=B stop, r=run start, s=run stop, q=quit')
    while True:
        try:
            key = input('Marker> ').strip().lower()
        except (EOFError, KeyboardInterrupt):
            break
        if key == 'q':
            break
        if key in markers:
            if not outlet.have_consumers():
                print('No connected LSL consumer yet; start the scenario and retry.')
                continue
            outlet.push_sample([markers[key]])
            print('Sent:', markers[key])
        else:
            print('Unknown command')


if __name__ == '__main__':
    main()
