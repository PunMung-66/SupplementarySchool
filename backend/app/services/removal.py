"""Deleting things that history may point at.

Rule (one place): a row nobody refers to is deleted for real. A row that check-ins, packages,
payments or the timetable still refer to is archived instead: it disappears from lists and pickers,
but old records and reports keep showing its name.
"""
from ..repositories.base import BaseRepository
from ..schemas import RemoveOut


def remove_or_archive(repo: BaseRepository, obj, references: int, what: str) -> RemoveOut:
    if references == 0:
        repo.delete(obj)
        return RemoveOut(deleted=True, archived=False, message=f"ลบ{what}แล้ว")
    obj.is_archived = True
    if hasattr(obj, "is_active"):
        obj.is_active = False
    repo.save(obj)
    return RemoveOut(deleted=False, archived=True,
                     message=f"ซ่อน{what}แล้ว (มีประวัติการใช้งาน จึงเก็บไว้ในรายงานเก่า แต่จะไม่แสดงในรายการอีก)")
