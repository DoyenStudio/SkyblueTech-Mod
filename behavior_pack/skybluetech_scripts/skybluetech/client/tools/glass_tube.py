# coding=utf-8
from mod.client.extraClientApi import GetLocalPlayerId
from skybluetech_scripts.tooldelta.cli import CF, LEVEL_ID

from ...common.events.misc.glass_tube import GlassTubeInteractFeedbackEvent

# 旧版资源包缺少 bottle.fill / bottle.empty 时回退到高音调水桶音效
_FALLBACK_SOUNDS = {
    "bottle.fill": ("bucket.fill_water", 0.75, 1.28),
    "bottle.empty": ("bucket.empty_water", 0.75, 1.28),
}


@GlassTubeInteractFeedbackEvent.Listen()
def on_glass_tube_interact_feedback(event):
    # type: (GlassTubeInteractFeedbackEvent) -> None
    if event.dim != CF.CreateGame(LEVEL_ID).GetCurrentDimension():
        return
    if event.sound_name:
        audio = CF.CreateCustomAudio(LEVEL_ID)
        pos = (event.x, event.y, event.z)
        audio_id = audio.PlayCustomMusic(
            event.sound_name,
            pos,
            event.volume,
            event.pitch,
            False,
            None,
        )
        if audio_id in (-4, "-4"):
            fallback = _FALLBACK_SOUNDS.get(event.sound_name)
            if fallback is not None:
                fb_sound, volume_scale, pitch_scale = fallback
                audio.PlayCustomMusic(
                    fb_sound,
                    pos,
                    min(1.0, event.volume * volume_scale),
                    event.pitch * pitch_scale,
                    False,
                    None,
                )
    if event.actor_id == GetLocalPlayerId():
        CF.CreatePlayer(LEVEL_ID).Swing()
        if event.tip_message:
            CF.CreateGame(LEVEL_ID).SetTipMessage(event.tip_message)
