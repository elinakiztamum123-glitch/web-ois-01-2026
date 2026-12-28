class FakeCatalogRepository:
    def __init__(self, clubs, rooms):
        self.clubs = list(clubs)
        self.rooms = list(rooms)

    def club(self, club_id):
        return next((club for club in self.clubs if club.id == club_id), None)

    def room(self, room_id):
        return next((room for room in self.rooms if room.id == room_id), None)


class FakeEventRepository:
    def __init__(self, events):
        self.events = list(events)

    def find_overlapping(self, room_id, starts_at, ends_at, exclude_id=None):
        return next(
            (
                event
                for event in self.events
                if event.id != exclude_id
                and event.room_id == room_id
                and event.status in ("pending", "published")
                and event.starts_at < ends_at
                and event.ends_at > starts_at
            ),
            None,
        )
