"""Load numbered sprite frames and play state-based animations."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Mapping

import pygame


ANIMATION_STATES = (
    "idle",
    "swim_up",
    "swim_down",
    "swim_left",
    "swim_right",
    "hit",
    "death",
    "headbutt",
    "invincible",
)
LOOPING_STATES = {
    "idle",
    "swim_up",
    "swim_down",
    "swim_left",
    "swim_right",
    "invincible",
}


class SpriteAnimator:
    """Loads state folders of numbered PNGs or a legacy horizontal sprite strip."""

    def __init__(
        self,
        sprite_directory: Path | None = None,
        frames_per_second: float = 8.0,
        frame_widths: Mapping[str, int] | None = None,
    ) -> None:
        if frames_per_second <= 0:
            raise ValueError("frames_per_second must be greater than zero")

        self.sprite_directory = sprite_directory or (
            Path(__file__).resolve().parent / "assets" / "turtle"
        )
        self.frames_per_second = frames_per_second
        self.animations: dict[str, list[pygame.Surface]] = {}
        self.current_state = "idle"
        self.frame_index = 0
        self.frame_timer = 0.0
        custom_widths = frame_widths or {}
        missing_states: list[str] = []
        idle_and_move_directory = self.sprite_directory / "idle_and_move"
        idle_and_move_paths = sorted(idle_and_move_directory.glob("*.png"))
        idle_and_move_frames = (
            [
                pygame.image.load(str(path)).convert_alpha()
                for path in idle_and_move_paths
            ]
            if idle_and_move_paths
            else []
        )

        for state in ANIMATION_STATES:
            if idle_and_move_frames and (
                state == "idle" or state.startswith("swim_")
            ):
                self.animations[state] = idle_and_move_frames
                continue

            state_directory = self.sprite_directory / state
            if state_directory.is_dir():
                frame_paths = sorted(state_directory.glob("*.png"))
                if frame_paths:
                    self.animations[state] = [
                        pygame.image.load(str(path)).convert_alpha()
                        for path in frame_paths
                    ]
                    continue

            sheet_path = self.sprite_directory / f"{state}.png"
            if state.startswith("swim_") and not sheet_path.is_file():
                sheet_path = self.sprite_directory / "swimming.png"
            if not sheet_path.is_file():
                missing_states.append(state)
                continue

            sheet = pygame.image.load(str(sheet_path)).convert_alpha()
            frame_width = custom_widths.get(state)
            if frame_width is None and state.startswith("swim_"):
                frame_width = custom_widths.get("swimming")
            if frame_width is None:
                frame_height = sheet.get_height()
                frame_width = (
                    frame_height
                    if sheet.get_width() % frame_height == 0
                    else sheet.get_width()
                )
            if frame_width <= 0 or sheet.get_width() % frame_width != 0:
                raise ValueError(
                    f"{sheet_path.name} must be a horizontal sprite strip with "
                    "equal-width frames. Configure frame_widths if needed."
                )
            self.animations[state] = [
                sheet.subsurface(
                    pygame.Rect(x, 0, frame_width, sheet.get_height())
                ).copy()
                for x in range(0, sheet.get_width(), frame_width)
            ]

        if missing_states:
            logging.info(
                "Optional turtle animation states not found in %s: %s. "
                "The game will use the idle sprite or placeholder for those states.",
                self.sprite_directory,
                ", ".join(missing_states),
            )

    @property
    def current_frame(self) -> pygame.Surface | None:
        frames = self._frames_for_state(self.current_state)
        if not frames:
            return None
        return frames[min(self.frame_index, len(frames) - 1)]

    def update(self, state: str, delta_time: float) -> None:
        if state not in ANIMATION_STATES:
            raise ValueError(f"Unknown turtle animation state: {state}")
        if state != self.current_state:
            self.current_state = state
            self.frame_index = 0
            self.frame_timer = 0.0

        frames = self._frames_for_state(state)
        if len(frames) <= 1:
            return

        self.frame_timer += delta_time
        frame_duration = 1.0 / self.frames_per_second
        while self.frame_timer >= frame_duration:
            self.frame_timer -= frame_duration
            if state in LOOPING_STATES:
                self.frame_index = (self.frame_index + 1) % len(frames)
            elif self.frame_index < len(frames) - 1:
                self.frame_index += 1
            else:
                break

    def _frames_for_state(self, state: str) -> list[pygame.Surface]:
        return self.animations.get(state) or self.animations.get("idle", [])
