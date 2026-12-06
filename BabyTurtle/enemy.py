"""Enemy behavior and placeholder rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Sequence

import pygame


EnemyKind = Literal["jellyfish", "shark", "sea_snake"]
JELLYFISH_ANIMATION_FPS = 5.0
JELLYFISH_SPRITE_SIZE = (42, 51)
JELLYFISH_SPRITE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "jellyfish"
SEA_SNAKE_ANIMATION_FPS = 5.0
SEA_SNAKE_SPRITE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "snake"
SHARK_ANIMATION_FPS = 8.0
SHARK_SPRITE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "shark"


class Enemy:
    _jellyfish_frames: tuple[pygame.Surface, ...] | None = None
    _sea_snake_frames: tuple[pygame.Surface, ...] | None = None
    _shark_frames: tuple[pygame.Surface, ...] | None = None
    _patrol_candidates: dict[
        tuple[tuple[str, ...], int, int, int],
        tuple[tuple[int, int, int, int, int], ...],
    ] = {}

    def __init__(
        self,
        kind: EnemyKind,
        x: float,
        y: float,
        patrol_start: float,
        patrol_end: float,
    ) -> None:
        self.kind = kind
        self.x = x
        self.y = y
        self.patrol_start = patrol_start
        self.patrol_end = patrol_end
        self.direction = 1
        self.alive = True
        self.phase = 0.0
        self.animation_timer = 0.0
        self.width, self.height = {
            "jellyfish": (42, 42),
            "shark": (96, 51),
            "sea_snake": (66, 30),
        }[kind]
        self.speed = {
            "jellyfish": 58.0,
            "shark": 105.0,
            "sea_snake": 78.0,
        }[kind]
        if kind == "jellyfish" and Enemy._jellyfish_frames is None:
            Enemy._jellyfish_frames = tuple(
                pygame.transform.scale(
                    image.subsurface(image.get_bounding_rect()).copy(),
                    JELLYFISH_SPRITE_SIZE,
                )
                for image in (
                    pygame.image.load(str(path)).convert_alpha()
                    for path in sorted(
                        JELLYFISH_SPRITE_DIRECTORY.glob("jellyfish_*.png")
                    )
                )
            )
        if kind == "sea_snake" and Enemy._sea_snake_frames is None:
            Enemy._sea_snake_frames = tuple(
                pygame.transform.scale(
                    image.subsurface(image.get_bounding_rect()).copy(),
                    (self.width, self.height),
                )
                for image in (
                    pygame.image.load(str(path)).convert_alpha()
                    for path in sorted(
                        SEA_SNAKE_SPRITE_DIRECTORY.glob("snake_*.png")
                    )
                )
            )
        if kind == "shark" and Enemy._shark_frames is None:
            Enemy._shark_frames = tuple(
                pygame.image.load(str(path)).convert_alpha()
                for path in sorted(SHARK_SPRITE_DIRECTORY.glob("shark_*.png"))
            )

    def configure_patrol(
        self,
        tile_grid: Sequence[Sequence[str]],
        tile_size: int,
        occupied: Sequence[pygame.Rect] = (),
    ) -> None:
        rows = len(tile_grid)
        columns = len(tile_grid[0])
        world_width = columns * tile_size
        max_x = world_width - self.width
        grid_key = tuple("".join(row) for row in tile_grid)
        cache_key = (grid_key, tile_size, self.width, self.height)
        candidates = Enemy._patrol_candidates.get(cache_key)
        if candidates is None:
            candidate_list: list[tuple[int, int, int, int, int]] = []
            for tile_row in range(1, rows - 1):
                candidate_y = (
                    tile_row * tile_size + tile_size // 2 - self.height // 2
                )
                blocked = bytearray(max_x + 1)
                first_solid_row = candidate_y // tile_size
                last_solid_row = (candidate_y + self.height - 1) // tile_size
                for solid_row in range(first_solid_row, last_solid_row + 1):
                    for column, tile in enumerate(tile_grid[solid_row]):
                        if tile != "#":
                            continue
                        blocked_left = max(
                            0, column * tile_size - self.width + 1
                        )
                        blocked_right = min(
                            max_x, (column + 1) * tile_size - 1
                        )
                        if blocked_left <= blocked_right:
                            blocked[blocked_left : blocked_right + 1] = (
                                b"\x01" * (blocked_right - blocked_left + 1)
                            )

                corridors: list[tuple[int, int]] = []
                x = 0
                while x <= max_x:
                    while x <= max_x and blocked[x]:
                        x += 1
                    if x > max_x:
                        break
                    corridor_start = x
                    while x < max_x and not blocked[x + 1]:
                        x += 1
                    corridors.append((corridor_start, x))
                    x += 1

                for tile_column in range(1, columns - 1):
                    center_x = tile_column * tile_size + tile_size // 2
                    candidate_x = center_x - self.width // 2
                    if candidate_x > max_x or blocked[candidate_x]:
                        continue
                    corridor = next(
                        (
                            bounds
                            for bounds in corridors
                            if bounds[0] <= candidate_x <= bounds[1]
                        ),
                        None,
                    )
                    if corridor is not None:
                        candidate_list.append(
                            (
                                candidate_x,
                                candidate_y,
                                corridor[0],
                                corridor[1],
                                tile_row,
                            )
                        )
            candidates = tuple(candidate_list)
            Enemy._patrol_candidates[cache_key] = candidates

        min_travel = max(
            1,
            round(
                max(0.0, self.patrol_end - self.patrol_start - self.width)
                * 1.5
            ),
        )
        original_center = (
            self.x + self.width / 2,
            self.y + self.height / 2,
        )
        best_wide: tuple[float, int, int, int, int] | None = None
        best_fallback: tuple[int, float, int, int, int, int] | None = None
        occupied_by_row: dict[int, tuple[pygame.Rect, ...]] = {}
        for tile_row in range(1, rows - 1):
            candidate_y = (
                tile_row * tile_size + tile_size // 2 - self.height // 2
            )
            occupied_by_row[tile_row] = tuple(
                expanded
                for rect in occupied
                for expanded in (rect.inflate(48, 48),)
                if candidate_y < expanded.bottom
                and candidate_y + self.height > expanded.top
            )

        for candidate_x, candidate_y, left, right, tile_row in candidates:
            candidate_rect = pygame.Rect(
                candidate_x, candidate_y, self.width, self.height
            )
            if any(
                candidate_rect.colliderect(rect)
                for rect in occupied_by_row[tile_row]
            ):
                continue
            travel = right - left
            distance = (
                (candidate_x + self.width / 2 - original_center[0]) ** 2
                + (candidate_y + self.height / 2 - original_center[1]) ** 2
            )
            fallback = (travel, distance, candidate_x, candidate_y, left, right)
            if best_fallback is None or (
                travel > best_fallback[0]
                or (travel == best_fallback[0] and distance < best_fallback[1])
            ):
                best_fallback = fallback
            if travel >= min_travel:
                wide = (distance, candidate_x, candidate_y, left, right)
                if best_wide is None or distance < best_wide[0]:
                    best_wide = wide

        if best_wide is not None:
            _, self.x, self.y, self.patrol_start, right = best_wide
        elif best_fallback is not None:
            _, _, self.x, self.y, self.patrol_start, right = best_fallback
        else:
            raise RuntimeError(f"No open water patrol area found for {self.kind}.")
        self.patrol_end = right + self.width

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x), round(self.y), self.width, self.height)

    def update(self, delta_time: float) -> None:
        if not self.alive:
            return
        self.phase += delta_time
        if self.kind in ("jellyfish", "sea_snake", "shark"):
            self.animation_timer += delta_time
        self.x += self.speed * self.direction * delta_time
        if self.x < self.patrol_start:
            self.x = self.patrol_start
            self.direction = 1
        elif self.x + self.width > self.patrol_end:
            self.x = self.patrol_end - self.width
            self.direction = -1

    def draw(
        self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0
    ) -> None:
        if not self.alive:
            return
        x = round(self.x - camera_x)
        y = round(self.y - camera_y)
        if self.kind == "jellyfish":
            frames = Enemy._jellyfish_frames
            if frames:
                frame_index = int(
                    self.animation_timer * JELLYFISH_ANIMATION_FPS
                ) % len(frames)
                frame = frames[frame_index]
                surface.blit(
                    frame,
                    frame.get_rect(
                        center=(
                            x + self.width // 2,
                            y + self.height // 2,
                        )
                    ),
                )
        elif self.kind == "shark":
            frames = Enemy._shark_frames
            if frames:
                frame_index = int(self.animation_timer * SHARK_ANIMATION_FPS) % len(
                    frames
                )
                frame = pygame.transform.scale(
                    frames[frame_index], (self.width, self.width)
                )
                if self.direction > 0:
                    frame = pygame.transform.flip(frame, True, False)
                frame_rect = frame.get_rect(
                    center=(
                        x + self.width // 2,
                        y + self.height // 2 + round(self.width * 5 / 64),
                    )
                )
                surface.blit(frame, frame_rect)
        elif self.kind == "sea_snake":
            frames = Enemy._sea_snake_frames
            if frames:
                frame_index = int(
                    self.animation_timer * SEA_SNAKE_ANIMATION_FPS
                ) % len(frames)
                frame = frames[frame_index]
                if self.direction > 0:
                    frame = pygame.transform.flip(frame, True, False)
                surface.blit(
                    frame,
                    frame.get_rect(
                        center=(
                            x + self.width // 2,
                            y + self.height // 2,
                        )
                    ),
                )
