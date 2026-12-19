"""实拍列表只包含已出版且具备授权的现场素材。"""

import sqlite3

from app.schemas.experience import Scene, SceneResponse, StationGuide
from app.schemas.policy import GuideRule


def list_scenes(connection: sqlite3.Connection, south: GuideRule) -> SceneResponse:
    rows = connection.execute(
        """SELECT id, venue, spot, asset_path, shot_at, credit, published_at
           FROM scene WHERE venue = 'yunmicheng' AND published_at IS NOT NULL
             AND rights_ok = 1 AND privacy_ok = 1
           ORDER BY shot_at DESC, id"""
    )
    scenes = [Scene(**row) for row in rows]
    return SceneResponse(
        scenes=scenes,
        scene_status="collected" if scenes else "not_collected",
        south_station=StationGuide(title="南京南站「青年之家」首站服务中心",
                                   items=south.data.items, evidence=south.sources),
    )
