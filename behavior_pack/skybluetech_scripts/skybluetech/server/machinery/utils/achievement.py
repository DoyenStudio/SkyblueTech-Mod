# coding=utf-8
from mod.server.extraServerApi import GetPlayerList
from skybluetech_scripts.tooldelta.srv import CF, LEVEL_ID


class Achievement(object):
    def __init__(self, node_id):
        # type: (str) -> None
        self.node_id = node_id

    def finish(self, player_id):
        # type: (str | None) -> bool
        if not player_id or player_id not in (GetPlayerList() or ()):
            return False
        return bool(
            CF.CreateAchievement(LEVEL_ID).SetNodeFinish(player_id, self.node_id)
        )


BUILD_DISTILLATION_COLUMN = Achievement("skybluetech:build_distillation_column")
BUILD_LARGE_REACTION_POOL = Achievement("skybluetech:build_large_reaction_pool")
BUILD_SEAWATER_PUMP = Achievement("skybluetech:build_seawater_pump")
