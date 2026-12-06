# coding=utf-8
from skybluetech_scripts.tooldelta.events.client import OnKeyPressInGame
from skybluetech_scripts.tooldelta.ui import (
    RegistToolDeltaScreen,
    SCREEN_BASE_PATH,
    ToolDeltaScreen,
)
from skybluetech_scripts.skybluetech.common.events.misc.auto_ejection_upgrader import (
    AutoEjectionUpgraderSettingsUpload,
)
from skybluetech_scripts.skybluetech.common.misc.auto_ejection_upgrader import (
    ALL_EJECTION_FACES,
    EJECTION_FACE_BUTTONS,
    IsValidAutoEjectionMask,
    K_UI_EJECT_MASK,
    SCREEN_NAME,
)

PANEL_PATH = SCREEN_BASE_PATH / "panel"

FACE_ON_FILL_COLOR = (0.969, 0.804, 0.580)
FACE_OFF_FILL_COLOR = (0.36, 0.38, 0.42)
FACE_ON_TEXT_COLOR = (0.14, 0.14, 0.14)
FACE_OFF_TEXT_COLOR = (0.88, 0.88, 0.88)


@RegistToolDeltaScreen(SCREEN_NAME)
class AutoEjectionSettingsUI(ToolDeltaScreen):
    def __init__(self, screen_name, screen_instance, params):
        ToolDeltaScreen.__init__(self, screen_name, screen_instance, params)
        raw_mask = (params or {}).get(K_UI_EJECT_MASK, ALL_EJECTION_FACES)
        self.mask = raw_mask if IsValidAutoEjectionMask(raw_mask) else ALL_EJECTION_FACES
        self.face_buttons = {}

    def OnCreate(self):
        panel = self.GetElement(PANEL_PATH)
        panel["close_btn"].asButton().SetCallback(self.on_close)
        panel["enable_all_btn"].asButton().SetCallback(self.on_enable_all)
        panel["disable_all_btn"].asButton().SetCallback(self.on_disable_all)
        for bit, ctrl_name, _ in EJECTION_FACE_BUTTONS:
            btn = panel[ctrl_name].asButton()
            btn.SetCallback(lambda _, bit=bit: self.toggle_face(bit))
            self.face_buttons[bit] = btn
        self.refresh_buttons()

    def toggle_face(self, bit):
        # type: (int) -> None
        self.set_mask(self.mask ^ (1 << bit))

    def on_enable_all(self, _):
        self.set_mask(ALL_EJECTION_FACES)

    def on_disable_all(self, _):
        self.set_mask(0)

    def set_mask(self, new_mask):
        # type: (int) -> None
        if new_mask == self.mask:
            return
        self.mask = new_mask
        self.refresh_buttons()
        AutoEjectionUpgraderSettingsUpload(self.mask).send()

    def refresh_buttons(self):
        for bit, btn in self.face_buttons.items():
            enabled = bool(self.mask & (1 << bit))
            fill = btn["fill"].asImage()
            fill.SetSpriteColor(FACE_ON_FILL_COLOR if enabled else FACE_OFF_FILL_COLOR)
            fill.SetAlpha(1.0)
            btn["dir_tip"].asLabel().SetColor(
                FACE_ON_TEXT_COLOR if enabled else FACE_OFF_TEXT_COLOR
            )

    def on_close(self, _):
        self.RemoveUI()

    @ToolDeltaScreen.Listen(OnKeyPressInGame)
    def on_key_press(self, event):
        # type: (OnKeyPressInGame) -> None
        if event.key == event.KeyBoardType.KEY_ESCAPE and event.isDown:
            self.RemoveUI()
