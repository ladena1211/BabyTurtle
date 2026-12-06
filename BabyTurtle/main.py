from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Sequence

import pygame

from enemy import Enemy
from player import MAX_HEADBUTT_CHARGES, MAX_HEALTH, Player


SCREEN_WIDTH = 1600
SCREEN_HEIGHT = 900
FPS = 60
TILE_SIZE = 48
MAP_COLUMNS = 120
MAP_ROWS = 52

WATER = (0, 255, 243)
TEXT = (235, 248, 255)
ROCK = (51, 105, 121)
MAP_LAYOUT_PATH = Path(__file__).resolve().parent / "assets" / "map_layout.json"
ROCK_TEXTURE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "rock"
HEART_ASSET_DIRECTORY = Path(__file__).resolve().parent / "assets" / "heart"
BOMB_SPRITE_PATH = Path(__file__).resolve().parent / "assets" / "bomb" / "bomb_01.png"
FOOD_ASSET_DIRECTORY = Path(__file__).resolve().parent / "assets" / "food"
MOM_SPRITE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "mom"
VOLCANO_SPRITE_DIRECTORY = Path(__file__).resolve().parent / "assets" / "volcano"
TITLE_IMAGE_PATH = (
    Path(__file__).resolve().parent / "assets" / "babyturtle_titlemenu_2.png"
)
HEART_ICON_SIZE = 28
HEART_ICON_GAP = 3
SHELL_ICON_SIZE = (36, 33)
SHELL_ICON_GAP = 4
VOLCANO_IDLE_SIZE = (84, 96)
VOLCANO_EXPLOSION_SIZE = (84, 116)
TORPEDO_SIZE = (44, 70)
MOM_SPRITE_SIZE = (128, 128)
MOM_ANIMATION_FPS = 5.0


class TileMap:
    """A large underwater world loaded from its default tile layout."""

    def __init__(self) -> None:
        self.world_width = MAP_COLUMNS * TILE_SIZE
        self.world_height = MAP_ROWS * TILE_SIZE
        self.grid: list[list[str]] = []
        self.solids: list[pygame.Rect] = []
        self.rock_tiles = [
            pygame.transform.scale(
                pygame.image.load(
                    str(ROCK_TEXTURE_DIRECTORY / f"newrock_{index}.png")
                ).convert_alpha(),
                (TILE_SIZE, TILE_SIZE),
            )
            for index in range(1, 8)
        ]
        self.load(MAP_LAYOUT_PATH)

    def _rebuild_solids(self) -> None:
        self.solids: list[pygame.Rect] = []
        for row_index, row in enumerate(self.grid):
            column = 0
            while column < MAP_COLUMNS:
                if row[column] != "#":
                    column += 1
                    continue
                first_column = column
                while column < MAP_COLUMNS and row[column] == "#":
                    column += 1
                self.solids.append(
                    pygame.Rect(
                        first_column * TILE_SIZE,
                        row_index * TILE_SIZE,
                        (column - first_column) * TILE_SIZE,
                        TILE_SIZE,
                    )
                )

    def find_open_item_center(
        self,
        preferred_center: tuple[int, int],
        sprite_size: tuple[int, int],
        occupied: Sequence[pygame.Rect],
    ) -> tuple[int, int]:
        nearest_center: tuple[int, int] | None = None
        nearest_distance: int | None = None
        sprite_width, sprite_height = sprite_size
        for row in range(1, MAP_ROWS - 1):
            for column in range(1, MAP_COLUMNS - 1):
                if self.grid[row][column] != ".":
                    continue
                center = (
                    column * TILE_SIZE + TILE_SIZE // 2,
                    row * TILE_SIZE + TILE_SIZE // 2,
                )
                candidate = pygame.Rect(0, 0, sprite_width, sprite_height)
                candidate.center = center
                if any(candidate.colliderect(rect) for rect in occupied):
                    continue
                distance = (
                    (center[0] - preferred_center[0]) ** 2
                    + (center[1] - preferred_center[1]) ** 2
                )
                if nearest_distance is None or distance < nearest_distance:
                    nearest_center = center
                    nearest_distance = distance
        if nearest_center is None:
            raise RuntimeError("No open map tile is available for an item.")
        return nearest_center

    def set_solid(self, column: int, row: int, solid: bool) -> bool:
        if not (0 < column < MAP_COLUMNS - 1 and 0 < row < MAP_ROWS - 1):
            return False
        self.grid[row][column] = "#" if solid else "."
        self._rebuild_solids()
        return True

    def save(self, path: Path) -> None:
        data = {
            "columns": MAP_COLUMNS,
            "rows": MAP_ROWS,
            "tiles": ["".join(row) for row in self.grid],
        }
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def load(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Map file must contain a JSON object.")
        if data.get("columns") != MAP_COLUMNS or data.get("rows") != MAP_ROWS:
            raise ValueError(
                f"Map dimensions must be {MAP_COLUMNS} columns by {MAP_ROWS} rows."
            )
        rows = data.get("tiles")
        if (
            not isinstance(rows, list)
            or len(rows) != MAP_ROWS
            or any(
                not isinstance(row, str)
                or len(row) != MAP_COLUMNS
                or any(tile not in ".#" for tile in row)
                for row in rows
            )
        ):
            raise ValueError("Map tiles must be rows of '.' and '#' characters.")
        if (
            any(tile != "#" for tile in rows[0])
            or any(tile != "#" for tile in rows[-1])
            or any(row[0] != "#" or row[-1] != "#" for row in rows)
        ):
            raise ValueError("The outer map border must remain solid.")

        self.grid = [list(row) for row in rows]
        self._rebuild_solids()

    def draw(
        self, surface: pygame.Surface, camera_x: float, camera_y: float
    ) -> None:
        first_column = max(0, int(camera_x // TILE_SIZE))
        last_column = min(
            MAP_COLUMNS, int((camera_x + SCREEN_WIDTH) // TILE_SIZE) + 1
        )
        first_row = max(0, int(camera_y // TILE_SIZE))
        last_row = min(
            MAP_ROWS, int((camera_y + SCREEN_HEIGHT) // TILE_SIZE) + 1
        )
        camera_offset_x = round(camera_x)
        camera_offset_y = round(camera_y)
        for row in range(first_row, last_row):
            for column in range(first_column, last_column):
                if self.grid[row][column] != "#":
                    continue
                screen_rect = pygame.Rect(
                    column * TILE_SIZE - camera_offset_x,
                    row * TILE_SIZE - camera_offset_y,
                    TILE_SIZE,
                    TILE_SIZE,
                )
                pygame.draw.rect(surface, (30, 52, 55), screen_rect)
                exposed = (
                    (row > 0 and self.grid[row - 1][column] != "#")
                    or (
                        row + 1 < MAP_ROWS
                        and self.grid[row + 1][column] != "#"
                    )
                    or (column > 0 and self.grid[row][column - 1] != "#")
                    or (
                        column + 1 < MAP_COLUMNS
                        and self.grid[row][column + 1] != "#"
                    )
                )
                texture_seed = column * 7 + row * 11 + column * row
                texture_index = (
                    1 + texture_seed % (len(self.rock_tiles) - 1)
                    if exposed and texture_seed % 5 == 0
                    else 0
                )
                surface.blit(self.rock_tiles[texture_index], screen_rect)


class Item:
    SPRITE_SIZE = 40
    _sprites: dict[str, pygame.Surface] = {}

    def __init__(self, kind: str, x: int, y: int) -> None:
        self.kind = kind
        self.rect = pygame.Rect(x, y, 28, 28)
        self.collected = False
        if not Item._sprites:
            sprites = {}
            for food_kind in (
                "seaweed",
                "kelp",
                "mango",
                "banana",
                "pineapple",
                "sikwasa",
                "dragonfruit",
            ):
                image = pygame.image.load(
                    str(FOOD_ASSET_DIRECTORY / f"{food_kind}.png")
                ).convert_alpha()
                image = image.subsurface(image.get_bounding_rect()).copy()
                scale = min(
                    self.SPRITE_SIZE / image.get_width(),
                    self.SPRITE_SIZE / image.get_height(),
                )
                size = (
                    max(1, round(image.get_width() * scale)),
                    max(1, round(image.get_height() * scale)),
                )
                sprites[food_kind] = pygame.transform.scale(image, size)
            Item._sprites = sprites
        self.sprite = Item._sprites[kind]

    def draw(
        self,
        surface: pygame.Surface,
        camera_x: float,
        camera_y: float = 0.0,
    ) -> None:
        if self.collected:
            return
        center = (
            self.rect.centerx - round(camera_x),
            self.rect.centery - round(camera_y),
        )
        surface.blit(self.sprite, self.sprite.get_rect(center=center))


class Hazard:
    _torpedo_image: pygame.Surface | None = None
    _volcano_idle_image: pygame.Surface | None = None
    _volcano_explosion_frames: tuple[pygame.Surface, ...] | None = None

    def __init__(
        self,
        kind: str,
        x: float,
        y: float,
        patrol_start: float = 0.0,
        patrol_end: float = 0.0,
        phase_offset: float = 0.0,
    ) -> None:
        self.kind = kind
        self.x = x
        self.y = y
        self.patrol_start = patrol_start
        self.patrol_end = patrol_end
        self.direction = 1
        self.speed = 125.0
        self.timer = phase_offset
        self.period = 4.8
        self.active_duration = 1.4
        if kind == "torpedo" and Hazard._torpedo_image is None:
            image = pygame.image.load(str(BOMB_SPRITE_PATH)).convert_alpha()
            image = image.subsurface(image.get_bounding_rect()).copy()
            Hazard._torpedo_image = pygame.transform.scale(image, TORPEDO_SIZE)
        if kind == "volcano" and Hazard._volcano_idle_image is None:
            idle_image = pygame.image.load(
                str(VOLCANO_SPRITE_DIRECTORY / "volcano_idle.png")
            ).convert_alpha()
            Hazard._volcano_idle_image = pygame.transform.scale(
                idle_image, VOLCANO_IDLE_SIZE
            )
            Hazard._volcano_explosion_frames = tuple(
                pygame.transform.scale(
                    pygame.image.load(
                        str(VOLCANO_SPRITE_DIRECTORY / f"volcano_{index:02}.png")
                    ).convert_alpha(),
                    VOLCANO_EXPLOSION_SIZE,
                )
                for index in range(1, 6)
            )

    @property
    def active(self) -> bool:
        return (
            self.kind == "volcano"
            and self.timer % self.period < self.active_duration
        )

    @property
    def rect(self) -> pygame.Rect:
        if self.kind == "torpedo":
            return pygame.Rect(round(self.x), round(self.y), *TORPEDO_SIZE)
        return pygame.Rect(round(self.x - 30), round(self.y - 180), 60, 180)

    def update(self, delta_time: float) -> None:
        if self.kind == "torpedo":
            return
        else:
            self.timer += delta_time

    def draw(
        self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0
    ) -> None:
        x = round(self.x - camera_x)
        y = round(self.y - camera_y)
        if self.kind == "torpedo":
            if Hazard._torpedo_image is not None:
                surface.blit(Hazard._torpedo_image, (x, y))
            return

        if self.active:
            frames = Hazard._volcano_explosion_frames
            if frames:
                elapsed = self.timer % self.period
                frame_index = min(
                    int(elapsed / self.active_duration * len(frames)),
                    len(frames) - 1,
                )
                image = frames[frame_index]
            else:
                image = None
        else:
            image = Hazard._volcano_idle_image

        if image is not None:
            surface.blit(image, image.get_rect(midbottom=(x, y)))


class Level:
    def __init__(self, tile_map: TileMap | None = None) -> None:
        self.tile_map = tile_map or TileMap()
        self.start_position = (4 * TILE_SIZE, 5 * TILE_SIZE)
        initial_enemies = [
            Enemy("jellyfish", 4580, 430, 4520, 4700),
            Enemy("shark", 4140, 760, 4020, 4350),
            Enemy("sea_snake", 3650, 1250, 3600, 3800),
            Enemy("jellyfish", 3160, 520, 3100, 3280),
            Enemy("shark", 2700, 1730, 2580, 2900),
            Enemy("sea_snake", 2240, 1110, 2180, 2380),
            Enemy("jellyfish", 1770, 1900, 1710, 1870),
            Enemy("shark", 1300, 880, 1170, 1500),
            Enemy("sea_snake", 850, 1370, 800, 990),
            Enemy("jellyfish", 560, 1850, 510, 680),
        ]
        self.enemies = []
        occupied_enemy_rects: list[pygame.Rect] = []
        for enemy in initial_enemies:
            enemy.configure_patrol(
                self.tile_map.grid, TILE_SIZE, occupied_enemy_rects
            )
            self.enemies.append(enemy)
            occupied_enemy_rects.append(enemy.rect.copy())

        enemy_kinds = [enemy.kind for enemy in initial_enemies]
        patrol_margins = {
            "jellyfish": 90,
            "shark": 165,
            "sea_snake": 100,
        }
        for spawn_index, kind in enumerate(enemy_kinds * 4):
            column = spawn_index % 8
            row = spawn_index // 8
            spawn_center_x = round(
                (column + 0.5) * self.tile_map.world_width / 8
            )
            spawn_center_y = round(
                (row + 0.5) * self.tile_map.world_height / 5
            )
            margin = patrol_margins[kind]
            enemy = Enemy(
                kind,
                spawn_center_x,
                spawn_center_y,
                spawn_center_x - margin,
                spawn_center_x + margin,
            )
            enemy.x -= enemy.width // 2
            enemy.y -= enemy.height // 2
            enemy.configure_patrol(
                self.tile_map.grid, TILE_SIZE, occupied_enemy_rects
            )
            self.enemies.append(enemy)
            occupied_enemy_rects.append(enemy.rect.copy())
        item_positions = [
            Item("seaweed", 4710, 600),
            Item("kelp", 4230, 380),
            Item("mango", 3760, 850),
            Item("banana", 3290, 1450),
            Item("pineapple", 2810, 920),
            Item("sikwasa", 3350, 900),
            Item("dragonfruit", 1630, 1120),
            Item("seaweed", 2340, 1840),
            Item("kelp", 1870, 650),
            Item("mango", 1400, 1580),
            Item("banana", 950, 1020),
            Item("seaweed", 600, 2100),
        ]
        self.items = []
        occupied_item_sprites: list[pygame.Rect] = []
        for item in item_positions:
            sprite_rect = item.sprite.get_rect(center=item.rect.center)
            if (
                any(item.rect.colliderect(solid) for solid in self.tile_map.solids)
                or any(
                    sprite_rect.colliderect(solid)
                    for solid in self.tile_map.solids
                )
                or any(
                    sprite_rect.colliderect(occupied)
                    for occupied in occupied_item_sprites
                )
            ):
                item.rect.center = self.tile_map.find_open_item_center(
                    item.rect.center,
                    item.sprite.get_size(),
                    occupied_item_sprites,
                )
                sprite_rect = item.sprite.get_rect(center=item.rect.center)
            self.items.append(item)
            occupied_item_sprites.append(sprite_rect)
        self.hazards = [
            Hazard("torpedo", 4480, 980, 4420, 4680),
            Hazard("volcano", 3560, 800, phase_offset=0.7),
            Hazard("torpedo", 3010, 380, 2960, 3230),
            Hazard("volcano", 2050, 1840, phase_offset=2.1),
            Hazard("torpedo", 1100, 580, 1040, 1280),
        ]
        self.goal = pygame.Rect(8 * TILE_SIZE, 43 * TILE_SIZE, 128, 132)


class SoundEffects:
    """Loads WAV files only when supplied; missing sounds do not block play."""

    FILENAMES = {
        "swimming": "swimming.wav",
        "hit": "hit.wav",
        "death": "death.wav",
    }

    def __init__(self) -> None:
        sounds_directory = Path(__file__).resolve().parent / "sounds"
        available = {
            name: sounds_directory / filename
            for name, filename in self.FILENAMES.items()
            if (sounds_directory / filename).is_file()
        }
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.swimming_channel: pygame.mixer.Channel | None = None

        if not available:
            logging.info("No WAV files found in %s; sound effects are disabled.", sounds_directory)
            return

        if pygame.mixer.get_init() is None:
            try:
                pygame.mixer.init()
            except pygame.error as error:
                logging.warning("Could not initialize Pygame audio: %s", error)
                return

        for name, path in available.items():
            try:
                self.sounds[name] = pygame.mixer.Sound(str(path))
            except pygame.error as error:
                logging.warning("Could not load sound %s: %s", path, error)

    def play(self, name: str) -> None:
        sound = self.sounds.get(name)
        if sound is not None:
            sound.play()

    def set_swimming(self, active: bool) -> None:
        sound = self.sounds.get("swimming")
        if not active or sound is None:
            self.stop_swimming()
            return
        if self.swimming_channel is None or not self.swimming_channel.get_busy():
            self.swimming_channel = sound.play(loops=-1)

    def stop_swimming(self) -> None:
        if self.swimming_channel is not None:
            self.swimming_channel.stop()
            self.swimming_channel = None


class Game:
    def __init__(self, screen: pygame.Surface) -> None:
        self.screen = screen
        self.title_font = pygame.font.Font(None, 66)
        self.font = pygame.font.Font(None, 30)
        self.hud_font = pygame.font.SysFont("malgungothic", 30, bold=True)
        self.pause_title_font = pygame.font.SysFont(
            "malgungothic", 52, bold=True
        )
        self.pause_action_font = pygame.font.SysFont(
            "malgungothic", 28, bold=True
        )
        self.pause_key_font = pygame.font.SysFont("malgungothic", 22, bold=True)
        self.pause_hint_font = pygame.font.SysFont("malgungothic", 20)
        self.small_font = pygame.font.Font(None, 22)
        self.title_image = pygame.image.load(str(TITLE_IMAGE_PATH)).convert()
        self.title_image_size = self.title_image.get_size()
        self.title_image = pygame.transform.smoothscale(
            self.title_image, (SCREEN_WIDTH, SCREEN_HEIGHT)
        )
        self.mom_images = tuple(
            pygame.transform.scale(
                pygame.image.load(
                    str(MOM_SPRITE_DIRECTORY / f"mom_{index:02}.png")
                ).convert_alpha(),
                MOM_SPRITE_SIZE,
            )
            for index in range(1, 5)
        )
        self.mom_animation_timer = 0.0
        self.heart_on_image = pygame.transform.scale(
            pygame.image.load(
                str(HEART_ASSET_DIRECTORY / "heart_on.png")
            ).convert_alpha(),
            (HEART_ICON_SIZE, HEART_ICON_SIZE),
        )
        self.heart_off_image = pygame.transform.scale(
            pygame.image.load(
                str(HEART_ASSET_DIRECTORY / "heart_off.png")
            ).convert_alpha(),
            (HEART_ICON_SIZE, HEART_ICON_SIZE),
        )
        shell_asset_directory = Path(__file__).resolve().parent / "assets" / "shell"
        self.shell_on_image = pygame.transform.scale(
            pygame.image.load(
                str(shell_asset_directory / "shell_on.png")
            ).convert_alpha(),
            SHELL_ICON_SIZE,
        )
        self.shell_off_image = pygame.transform.scale(
            pygame.image.load(
                str(shell_asset_directory / "shell_off.png")
            ).convert_alpha(),
            SHELL_ICON_SIZE,
        )
        self.running = True
        self.state = "title"
        self.audio = SoundEffects()
        self.level = Level()
        self.player = Player()
        self.player.x, self.player.y = self.level.start_position
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.editor_notice = "Left click: place   Right click: remove"
        self._update_camera()

    def start_game(self) -> None:
        self.audio.stop_swimming()
        self.level = Level(self.level.tile_map)
        self.player = Player()
        self.player.x, self.player.y = self.level.start_position
        self._update_camera()
        self.state = "playing"

    def _update_camera(self) -> None:
        camera_limit_x = max(0, self.level.tile_map.world_width - SCREEN_WIDTH)
        camera_limit_y = max(0, self.level.tile_map.world_height - SCREEN_HEIGHT)
        self.camera_x = max(
            0.0,
            min(
                camera_limit_x,
                self.player.rect.centerx - SCREEN_WIDTH * 0.4,
            ),
        )
        self.camera_y = max(
            0.0,
            min(
                camera_limit_y,
                self.player.rect.centery - SCREEN_HEIGHT * 0.5,
            ),
        )

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            self.audio.stop_swimming()
            return
        if self.state == "title" and event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == pygame.BUTTON_LEFT:
                if self._title_button_rect("start").collidepoint(event.pos):
                    self.start_game()
                elif self._title_button_rect("quit").collidepoint(event.pos):
                    self.running = False
                    self.audio.stop_swimming()
            return
        if self.state == "editor" and event.type == pygame.MOUSEBUTTONDOWN:
            self._edit_tile(event.pos, event.button)
            return
        if event.type != pygame.KEYDOWN:
            return

        if self.state == "title":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start_game()
            elif event.key == pygame.K_e:
                self.state = "editor"
            elif event.key == pygame.K_ESCAPE:
                self.running = False
                self.audio.stop_swimming()
        elif self.state == "editor":
            if event.key == pygame.K_ESCAPE:
                self.state = "title"
            elif event.key == pygame.K_RETURN:
                self.start_game()
            elif (
                event.key == pygame.K_s
                and getattr(event, "mod", 0) & pygame.KMOD_CTRL
            ):
                self._save_editor_map()
            elif event.key == pygame.K_l:
                self._load_editor_map()
            elif event.key == pygame.K_r:
                self.level.tile_map = TileMap()
                self.editor_notice = "Map reset to the original layout."
        elif self.state == "playing":
            if event.key == pygame.K_ESCAPE:
                self.state = "paused"
                self.audio.stop_swimming()
            elif event.key == pygame.K_q:
                self.player.use_headbutt()
        elif self.state == "paused":
            if event.key == pygame.K_ESCAPE:
                self.running = False
                self.audio.stop_swimming()
            elif event.key == pygame.K_RETURN:
                self.state = "playing"
            elif event.key == pygame.K_r:
                self.start_game()
            elif event.key == pygame.K_m:
                self.state = "title"
        elif self.state in ("game_over", "clear"):
            if event.key in (pygame.K_RETURN, pygame.K_r):
                self.start_game()
            elif event.key == pygame.K_ESCAPE:
                self.state = "title"

    def _edit_tile(self, position: tuple[int, int], button: int) -> None:
        if button not in (pygame.BUTTON_LEFT, pygame.BUTTON_RIGHT):
            return

        column = int((position[0] + self.camera_x) // TILE_SIZE)
        row = int((position[1] + self.camera_y) // TILE_SIZE)
        if not (0 <= column < MAP_COLUMNS and 0 <= row < MAP_ROWS):
            return
        tile_rect = pygame.Rect(
            column * TILE_SIZE, row * TILE_SIZE, TILE_SIZE, TILE_SIZE
        )
        if button == pygame.BUTTON_LEFT and (
            tile_rect.colliderect(self.player.rect)
            or tile_rect.colliderect(self.level.goal)
        ):
            self.level.tile_map.set_solid(column, row, False)
            self.editor_notice = "Keep the start and goal areas clear."
            return
        if not self.level.tile_map.set_solid(
            column, row, button == pygame.BUTTON_LEFT
        ):
            self.editor_notice = "The outer map border cannot be changed."
            return

        self.editor_notice = (
            f"Placed block at ({column}, {row})."
            if button == pygame.BUTTON_LEFT
            else f"Removed block at ({column}, {row})."
        )

    def _save_editor_map(self) -> None:
        try:
            self.level.tile_map.save(MAP_LAYOUT_PATH)
        except OSError as error:
            logging.error("Could not save map to %s: %s", MAP_LAYOUT_PATH, error)
            self.editor_notice = f"Save failed: {error}"
            return
        self.editor_notice = f"Map saved to {MAP_LAYOUT_PATH.name}."

    def _load_editor_map(self) -> None:
        try:
            self.level.tile_map.load(MAP_LAYOUT_PATH)
        except (OSError, ValueError) as error:
            logging.error("Could not load map from %s: %s", MAP_LAYOUT_PATH, error)
            self.editor_notice = f"Load failed: {error}"
            return
        self.editor_notice = f"Loaded {MAP_LAYOUT_PATH.name}."

    def _damage_player(self) -> None:
        if self.player.take_damage():
            self.audio.play("hit")

    def update(self, delta_time: float) -> None:
        self.mom_animation_timer += delta_time
        if self.state == "editor":
            self.audio.stop_swimming()
            keys = pygame.key.get_pressed()
            horizontal = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(
                keys[pygame.K_LEFT] or keys[pygame.K_a]
            )
            vertical = int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(
                keys[pygame.K_UP] or keys[pygame.K_w]
            )
            speed = 700.0 * delta_time
            camera_limit_x = self.level.tile_map.world_width - SCREEN_WIDTH
            camera_limit_y = self.level.tile_map.world_height - SCREEN_HEIGHT
            self.camera_x = max(
                0.0, min(camera_limit_x, self.camera_x + horizontal * speed)
            )
            self.camera_y = max(
                0.0, min(camera_limit_y, self.camera_y + vertical * speed)
            )
            return
        if self.state == "game_over":
            self.player.animator.update("death", delta_time)
            self.audio.stop_swimming()
            return
        if self.state != "playing":
            self.audio.stop_swimming()
            return

        keys = pygame.key.get_pressed()
        self.player.update(
            delta_time,
            keys,
            self.level.tile_map.solids,
            self.level.enemies,
        )
        self.audio.set_swimming(
            self.player.is_moving and self.player.stun_timer <= 0.0
        )
        for enemy in self.level.enemies:
            enemy.update(delta_time)
        for hazard in self.level.hazards:
            hazard.update(delta_time)

        player_rect = self.player.rect
        for item in self.level.items:
            if not item.collected and player_rect.colliderect(item.rect):
                self.player.collect(item.kind)
                item.collected = True

        for enemy in self.level.enemies:
            if enemy.alive and player_rect.colliderect(enemy.rect):
                self._damage_player()
        for hazard in self.level.hazards:
            if hazard.rect.colliderect(player_rect) and (
                hazard.kind != "volcano" or hazard.active
            ):
                self._damage_player()

        if self.player.health <= 0:
            self.state = "game_over"
            self.audio.stop_swimming()
            self.audio.play("death")
        elif player_rect.colliderect(self.level.goal):
            self.state = "clear"
            self.audio.stop_swimming()

        self._update_camera()

    def draw_background(self) -> None:
        self.screen.fill(WATER)

    def draw_goal(self) -> None:
        goal = self.level.goal.move(-round(self.camera_x), -round(self.camera_y))
        frame_index = int(self.mom_animation_timer * MOM_ANIMATION_FPS) % len(
            self.mom_images
        )
        mom_image = self.mom_images[frame_index]
        self.screen.blit(
            mom_image,
            mom_image.get_rect(center=goal.center),
        )

    def draw_hud(self) -> None:
        pygame.draw.rect(self.screen, (3, 38, 63), (15, 14, 395, 80), border_radius=10)
        pygame.draw.rect(
            self.screen, (90, 156, 176), (15, 14, 395, 80), 2, border_radius=10
        )
        self._draw_text(
            "체력",
            self.hud_font,
            TEXT,
            30,
            25,
            centered=False,
        )
        for index in range(MAX_HEALTH):
            heart_image = (
                self.heart_on_image
                if index < self.player.health
                else self.heart_off_image
            )
            heart_x = 100 + index * (HEART_ICON_SIZE + HEART_ICON_GAP)
            self.screen.blit(heart_image, (heart_x, 23))
        self._draw_text(
            "몸통 박치기",
            self.hud_font,
            TEXT,
            30,
            58,
            centered=False,
        )
        shell_start_x = 200
        for index in range(MAX_HEADBUTT_CHARGES):
            shell_image = (
                self.shell_on_image
                if index < self.player.headbutt_charges
                else self.shell_off_image
            )
            shell_x = shell_start_x + index * (
                SHELL_ICON_SIZE[0] + SHELL_ICON_GAP
            )
            self.screen.blit(shell_image, (shell_x, 58))

        buffs = []
        if self.player.speed_timer > 0:
            buffs.append(f"SPEED BOOST {self.player.speed_timer:.0f}s")
        if self.player.fruit_invincibility_timer > 0:
            buffs.append(
                f"INVINCIBLE {self.player.fruit_invincibility_timer:.0f}s"
            )
        if self.player.stun_timer > 0:
            buffs.append(f"STUNNED {self.player.stun_timer:.1f}s")
        if buffs:
            label = self.small_font.render("  |  ".join(buffs), True, TEXT)
            self.screen.blit(label, (430, 25))

    def _draw_text(
        self,
        text: str,
        font: pygame.font.Font,
        color: tuple[int, int, int],
        x: int,
        y: int,
        centered: bool = True,
    ) -> None:
        image = font.render(text, True, color)
        rect = image.get_rect()
        if centered:
            rect.center = (x, y)
        else:
            rect.topleft = (x, y)
        self.screen.blit(image, rect)

    def draw_overlay(self, title: str, lines: Sequence[str]) -> None:
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((2, 20, 37, 190))
        self.screen.blit(overlay, (0, 0))
        self._draw_text(title, self.title_font, TEXT, SCREEN_WIDTH // 2, 220)
        for index, line in enumerate(lines):
            self._draw_text(
                line,
                self.font,
                TEXT,
                SCREEN_WIDTH // 2,
                300 + index * 42,
            )

    def draw_pause_overlay(self) -> None:
        veil = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        veil.fill((1, 13, 27, 195))
        self.screen.blit(veil, (0, 0))

        panel = pygame.Rect(490, 150, 620, 600)
        shadow = pygame.Surface(panel.size, pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 75))
        self.screen.blit(shadow, (panel.x, panel.y + 10))
        pygame.draw.rect(
            self.screen, (5, 31, 49), panel, border_radius=22
        )
        pygame.draw.rect(
            self.screen, (60, 151, 174), panel, 2, border_radius=22
        )
        pygame.draw.rect(
            self.screen,
            (62, 217, 207),
            (panel.x + 2, panel.y + 2, panel.width - 4, 6),
            border_radius=4,
        )

        self._draw_text(
            "일시정지",
            self.pause_title_font,
            (239, 249, 252),
            panel.centerx,
            panel.y + 87,
        )
        self._draw_text(
            "게임이 잠시 멈췄습니다",
            self.pause_action_font,
            (156, 190, 201),
            panel.centerx,
            panel.y + 151,
        )

        actions = (
            ("ENTER", "계속하기"),
            ("R", "처음부터 다시 시작"),
            ("M", "메인 메뉴로 이동"),
            ("ESC", "게임 종료"),
        )
        for index, (key, label) in enumerate(actions):
            row = pygame.Rect(
                panel.x + 38,
                panel.y + 215 + index * 76,
                panel.width - 76,
                60,
            )
            pygame.draw.rect(
                self.screen, (9, 43, 61), row, border_radius=10
            )
            key_rect = pygame.Rect(row.x + 12, row.y + 8, 112, 44)
            pygame.draw.rect(
                self.screen, (13, 68, 84), key_rect, border_radius=8
            )
            pygame.draw.rect(
                self.screen, (55, 157, 176), key_rect, 1, border_radius=8
            )
            self._draw_text(
                key,
                self.pause_key_font,
                (126, 234, 224),
                key_rect.centerx,
                key_rect.centery,
            )
            self._draw_text(
                label,
                self.pause_action_font,
                (230, 242, 245),
                row.x + 148,
                row.y + 14,
                centered=False,
            )

        pygame.draw.line(
            self.screen,
            (35, 75, 91),
            (panel.x + 38, panel.bottom - 62),
            (panel.right - 38, panel.bottom - 62),
            1,
        )
        self._draw_text(
            "방향키 또는 WASD로 이동",
            self.pause_hint_font,
            (130, 165, 177),
            panel.centerx,
            panel.bottom - 34,
        )

    def draw_editor_grid(self) -> None:
        first_column = max(0, int(self.camera_x // TILE_SIZE))
        last_column = min(
            MAP_COLUMNS, int((self.camera_x + SCREEN_WIDTH) // TILE_SIZE) + 1
        )
        first_row = max(0, int(self.camera_y // TILE_SIZE))
        last_row = min(
            MAP_ROWS, int((self.camera_y + SCREEN_HEIGHT) // TILE_SIZE) + 1
        )
        for column in range(first_column, last_column + 1):
            x = column * TILE_SIZE - round(self.camera_x)
            pygame.draw.line(
                self.screen, (95, 155, 172), (x, 0), (x, SCREEN_HEIGHT), 1
            )
        for row in range(first_row, last_row + 1):
            y = row * TILE_SIZE - round(self.camera_y)
            pygame.draw.line(
                self.screen, (95, 155, 172), (0, y), (SCREEN_WIDTH, y), 1
            )

        mouse_x, mouse_y = pygame.mouse.get_pos()
        column = int((mouse_x + self.camera_x) // TILE_SIZE)
        row = int((mouse_y + self.camera_y) // TILE_SIZE)
        if 0 <= column < MAP_COLUMNS and 0 <= row < MAP_ROWS:
            tile_rect = pygame.Rect(
                column * TILE_SIZE - round(self.camera_x),
                row * TILE_SIZE - round(self.camera_y),
                TILE_SIZE,
                TILE_SIZE,
            )
            pygame.draw.rect(self.screen, (255, 223, 123), tile_rect, 2)

    def draw_editor_hud(self) -> None:
        panel = pygame.Rect(15, SCREEN_HEIGHT - 130, SCREEN_WIDTH - 30, 115)
        pygame.draw.rect(self.screen, (3, 38, 63), panel, border_radius=10)
        pygame.draw.rect(
            self.screen, (90, 156, 176), panel, 2, border_radius=10
        )
        self._draw_text(
            "MAP EDITOR",
            self.font,
            TEXT,
            panel.x + 16,
            panel.y + 10,
            centered=False,
        )
        self._draw_text(
            "Left click: place   Right click: remove   Arrows/WASD: move view",
            self.small_font,
            TEXT,
            panel.x + 16,
            panel.y + 38,
            centered=False,
        )
        self._draw_text(
            "Ctrl+S: save   L: load   R: reset   Enter: playtest   Esc: title",
            self.small_font,
            TEXT,
            panel.x + 16,
            panel.y + 62,
            centered=False,
        )
        self._draw_text(
            self.editor_notice,
            self.small_font,
            (255, 223, 123),
            panel.x + 16,
            panel.y + 86,
            centered=False,
        )

    def _title_button_rect(self, button: str) -> pygame.Rect:
        image_width, image_height = self.title_image_size
        if button == "start":
            source_rect = pygame.Rect(500, 400, 370, 90)
        elif button == "quit":
            source_rect = pygame.Rect(540, 500, 270, 90)
        else:
            raise ValueError(f"Unknown title menu button: {button}")
        return pygame.Rect(
            round(source_rect.x * SCREEN_WIDTH / image_width),
            round(source_rect.y * SCREEN_HEIGHT / image_height),
            round(source_rect.width * SCREEN_WIDTH / image_width),
            round(source_rect.height * SCREEN_HEIGHT / image_height),
        )

    def draw(self) -> None:
        if self.state == "title":
            self.screen.blit(self.title_image, (0, 0))
            return

        self.draw_background()
        self.level.tile_map.draw(self.screen, self.camera_x, self.camera_y)
        if self.state == "editor":
            self.draw_editor_grid()
        self.draw_goal()
        for item in self.level.items:
            item.draw(self.screen, self.camera_x, self.camera_y)
        for hazard in self.level.hazards:
            hazard.draw(self.screen, self.camera_x, self.camera_y)
        for enemy in self.level.enemies:
            enemy.draw(self.screen, self.camera_x, self.camera_y)
        self.player.draw(self.screen, self.camera_x, self.camera_y)
        if self.state == "editor":
            self.draw_editor_hud()
        else:
            self.draw_hud()

        if self.state == "editor":
            return
        elif self.state == "paused":
            self.draw_pause_overlay()
        elif self.state == "game_over":
            self.draw_overlay(
                "GAME OVER", ("Press Enter or R to try again", "Esc: Title")
            )
        elif self.state == "clear":
            self.draw_overlay(
                "YOU FOUND MOM!",
                ("The baby turtle is safely reunited with its mother.", "Enter: Play again"),
            )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Baby Turtle")
    clock = pygame.time.Clock()
    game = Game(screen)

    while game.running:
        delta_time = min(clock.tick(FPS) / 1000.0, 0.05)
        for event in pygame.event.get():
            game.handle_event(event)
        game.update(delta_time)
        game.draw()
        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
