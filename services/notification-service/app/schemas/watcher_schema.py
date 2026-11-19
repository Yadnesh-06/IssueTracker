from uuid import UUID

from pydantic import BaseModel


class WatchersResponse(BaseModel):
    watcher_ids: list[UUID]
    watching: bool
