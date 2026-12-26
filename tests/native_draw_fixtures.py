"""In-process stand-ins for the native window tests; never open a device."""
from drawvoice.voice import VoiceEvent


class SyntheticMic:
    def __init__(self):
        self.events = []
        self.starts = 0
        self.capturing = False

    def start(self):
        assert not self.capturing, "unexpected restart"
        self.starts += 1
        self.capturing = True
        return self.starts

    def stop(self):
        self.capturing = False
        self.events.clear()

    def poll(self):
        events, self.events = self.events, []
        return events

    def emit(self, kind, turn, text="", *, session=1):
        self.events.append(VoiceEvent(session, kind, turn, text))
