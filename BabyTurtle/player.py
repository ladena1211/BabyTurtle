"""Player controls, combat, item effects, and turtle rendering."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Mapping, Sequence

import pygame

from animation import SpriteAnimator

if TYPE_CHECKING:
    from enemy import Enemy


MAX_HEALTH = 4
MAX_HEADBUTT_CHARGES = 3
PLAYER_SPEED = 235.0
HEADBUTT_DASH_SPEED = 720.0
HEADBUTT_DASH_DURATION = 0.22

SHELL = (91, 174, 111)
SHELL_LIGHT = (154, 211, 129)


class Player:
    def __init__(
        self,
        sprite_directory: Path | None = None,
        frame_widths: Mapping[str, int] | None = None,
    ) -> None:
        self.width = 36
        self.height = 30
        self.x = 88.0
        self.y = 470.0
        self.velocity_x = 0.0
        self.velocity_y = 0.0
        self.facing = 1
        self.facing_direction = (1.0, 0.0)
        self.health = MAX_HEALTH
        self.headbutt_charges = MAX_HEADBUTT_CHARGES
        self.invulnerability_timer = 0.0
        self.hit_timer = 0.0
        self.speed_timer = 0.0
        self.fruit_invincibility_timer = 0.0
        self.stun_timer = 0.0
        self.attack_cooldown = 0.0
        self.attack_flash_timer = 0.0
        self.headbutt_dash_timer = 0.0
        self.animator = SpriteAnimator(
            sprite_directory, frame_widths=frame_widths
        )

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x), round(self.y), self.width, self.height)

    @property
    def is_moving(self) -> bool:
        return abs(self.velocity_x) > 10 or abs(self.velocity_y) > 10

    def _move_axis(
        self, amount: float, horizontal: bool, solids: Sequence[pygame.Rect]
    ) -> None:
        if horizontal:
            self.x += amount
        else:
            self.y += amount

        player_rect = self.rect
        for solid in solids:
            if not player_rect.colliderect(solid):
                continue
            if horizontal:
                if amount > 0:
                    self.x = float(solid.left - self.width)
                elif amount < 0:
                    self.x = float(solid.right)
                self.velocity_x = 0.0
            else:
                if amount > 0:
                    self.y = float(solid.top - self.height)
                elif amount < 0:
                    self.y = float(solid.bottom)
                self.velocity_y = 0.0
            player_rect = self.rect

    def update(
        self,
        delta_time: float,
        keys: pygame.key.ScancodeWrapper,
        solids: Sequence[pygame.Rect],
        enemies: Sequence[Enemy] = (),
    ) -> None:
        self.invulnerability_timer = max(
            0.0, self.invulnerability_timer - delta_time
        )
        self.hit_timer = max(0.0, self.hit_timer - delta_time)
        self.speed_timer = max(0.0, self.speed_timer - delta_time)
        self.fruit_invincibility_timer = max(
            0.0, self.fruit_invincibility_timer - delta_time
        )
        self.stun_timer = max(0.0, self.stun_timer - delta_time)
        self.attack_cooldown = max(0.0, self.attack_cooldown - delta_time)
        self.attack_flash_timer = max(0.0, self.attack_flash_timer - delta_time)

        if self.stun_timer > 0.0:
            self.velocity_x = 0.0
            self.velocity_y = 0.0
            self.animator.update("hit", delta_time)
            return

        if self.headbutt_dash_timer > 0.0:
            self._update_headbutt_dash(delta_time, solids, enemies)
            return

        horizontal = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(
            keys[pygame.K_LEFT] or keys[pygame.K_a]
        )
        vertical = int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(
            keys[pygame.K_UP] or keys[pygame.K_w]
        )
        if horizontal:
            self.facing = 1 if horizontal > 0 else -1

        input_length = math.hypot(horizontal, vertical)
        if input_length:
            horizontal /= input_length
            vertical /= input_length
            self.facing_direction = (horizontal, vertical)

        speed = PLAYER_SPEED * (1.2 if self.speed_timer > 0.0 else 1.0)
        acceleration = 1100.0
        friction = 900.0
        if horizontal:
            self.velocity_x += horizontal * acceleration * delta_time
        else:
            self.velocity_x = _approach_zero(self.velocity_x, friction * delta_time)
        if vertical:
            self.velocity_y += vertical * acceleration * delta_time
        else:
            self.velocity_y = _approach_zero(self.velocity_y, friction * delta_time)

        self.velocity_x = max(-speed, min(speed, self.velocity_x))
        self.velocity_y = max(-speed, min(speed, self.velocity_y))
        self._move_axis(self.velocity_x * delta_time, True, solids)
        self._move_axis(self.velocity_y * delta_time, False, solids)
        self.animator.update(self._animation_state(), delta_time)

    def _update_headbutt_dash(
        self,
        delta_time: float,
        solids: Sequence[pygame.Rect],
        enemies: Sequence[Enemy],
    ) -> None:
        direction_x, direction_y = self.facing_direction
        dash_delta_time = min(delta_time, self.headbutt_dash_timer)
        self.velocity_x = direction_x * HEADBUTT_DASH_SPEED
        self.velocity_y = direction_y * HEADBUTT_DASH_SPEED
        movement_x = self.velocity_x * dash_delta_time
        movement_y = self.velocity_y * dash_delta_time
        step_count = max(
            1,
            math.ceil(
                max(abs(movement_x), abs(movement_y))
                / max(1, min(self.width, self.height) / 2)
            ),
        )
        hit_wall = False
        for _ in range(step_count):
            self._move_axis(movement_x / step_count, True, solids)
            if direction_x != 0.0 and self.velocity_x == 0.0:
                hit_wall = True
                break
            self._move_axis(movement_y / step_count, False, solids)
            if direction_y != 0.0 and self.velocity_y == 0.0:
                hit_wall = True
                break

        for enemy in enemies:
            if enemy.alive and self.rect.colliderect(enemy.rect):
                enemy.alive = False

        self.headbutt_dash_timer = max(
            0.0, self.headbutt_dash_timer - dash_delta_time
        )
        if hit_wall or self.headbutt_dash_timer <= 0.0:
            self.headbutt_dash_timer = 0.0
            self.velocity_x = 0.0
            self.velocity_y = 0.0
        self.animator.update(self._animation_state(), delta_time)

    def _animation_state(self) -> str:
        if self.health <= 0:
            return "death"
        if self.attack_flash_timer > 0.0:
            return "headbutt"
        if self.hit_timer > 0.0:
            return "hit"
        if self.fruit_invincibility_timer > 0.0:
            return "invincible"
        if self.is_moving:
            if abs(self.velocity_y) > abs(self.velocity_x):
                return "swim_up" if self.velocity_y < 0 else "swim_down"
            return "swim_left" if self.velocity_x < 0 else "swim_right"
        return "idle"

    def take_damage(self) -> bool:
        if (
            self.fruit_invincibility_timer > 0.0
            or self.invulnerability_timer > 0.0
        ):
            return False
        self.health = max(0, self.health - 1)
        self.invulnerability_timer = 1.0
        self.hit_timer = 0.65
        if self.stun_timer > 0.0:
            self.stun_timer = 0.0
        return True

    def use_headbutt(self) -> bool:
        if (
            self.headbutt_charges <= 0
            or self.attack_cooldown > 0.0
            or self.stun_timer > 0.0
            or self.health <= 0
        ):
            return False
        self.headbutt_charges -= 1
        self.attack_cooldown = 0.45
        self.attack_flash_timer = max(
            0.45,
            len(self.animator.animations.get("headbutt", []))
            / self.animator.frames_per_second,
        )
        self.headbutt_dash_timer = HEADBUTT_DASH_DURATION
        return True

    def collect(self, item_kind: str) -> None:
        if item_kind == "seaweed":
            self.health = min(MAX_HEALTH, self.health + 1)
        elif item_kind == "kelp":
            self.headbutt_charges = min(
                MAX_HEADBUTT_CHARGES, self.headbutt_charges + 1
            )
        elif item_kind == "mango":
            self.speed_timer = max(self.speed_timer, 10.0)
        elif item_kind == "banana":
            self.fruit_invincibility_timer = max(
                self.fruit_invincibility_timer, 10.0
            )
        elif item_kind == "pineapple":
            self.health = min(MAX_HEALTH, self.health + 2)
        elif item_kind == "sikwasa":
            self.fruit_invincibility_timer = max(
                self.fruit_invincibility_timer, 5.0
            )
        elif item_kind == "dragonfruit":
            self.speed_timer = max(self.speed_timer, 5.0)

    def draw(
        self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0
    ) -> None:
        if (
            self.health > 0
            and self.invulnerability_timer > 0.0
            and self.fruit_invincibility_timer <= 0.0
            and int(self.invulnerability_timer * 12) % 2 == 0
        ):
            return

        sprite = self.animator.current_frame
        if sprite is not None:
            scale = min(64 / sprite.get_width(), 64 / sprite.get_height())
            size = (
                max(1, round(sprite.get_width() * scale)),
                max(1, round(sprite.get_height() * scale)),
            )
            rendered_sprite = pygame.transform.scale(sprite, size)
            state = self.animator.current_state
            facing_right = state == "swim_right" or (
                state != "swim_left" and self.facing > 0
            )
            if facing_right:
                rendered_sprite = pygame.transform.flip(rendered_sprite, True, False)
            sprite_rect = rendered_sprite.get_rect(
                center=(
                    round(self.rect.centerx - camera_x),
                    round(self.rect.centery - camera_y),
                )
            )
            surface.blit(rendered_sprite, sprite_rect)
            return

        self._draw_placeholder(surface, camera_x, camera_y)

    def _draw_placeholder(
        self, surface: pygame.Surface, camera_x: float, camera_y: float
    ) -> None:
        screen_x = round(self.x - camera_x)
        screen_y = round(self.y - camera_y)
        body = pygame.Rect(screen_x, screen_y + 4, self.width, self.height - 4)
        head_x = screen_x + (self.width + 3 if self.facing > 0 else -3)
        head = pygame.Rect(head_x, screen_y + 5, 19, 19)
        flipper_color = (116, 190, 132)

        pygame.draw.ellipse(surface, SHELL, body)
        pygame.draw.ellipse(surface, SHELL_LIGHT, body.inflate(-10, -8))
        pygame.draw.ellipse(
            surface, flipper_color, (screen_x + 2, screen_y + 21, 14, 8)
        )
        pygame.draw.ellipse(
            surface, flipper_color, (screen_x + 19, screen_y + 21, 14, 8)
        )
        pygame.draw.ellipse(surface, (196, 224, 142), head)
        eye_x = head.centerx + (4 if self.facing > 0 else -4)
        pygame.draw.circle(surface, (20, 42, 45), (eye_x, head.centery - 2), 2)

        if self.attack_flash_timer > 0.0:
            attack_x = screen_x + (self.width if self.facing > 0 else -42)
            pygame.draw.ellipse(
                surface, (255, 223, 123), (attack_x, screen_y + 3, 42, 23), 3
            )


def _approach_zero(value: float, amount: float) -> float:
    if value > 0.0:
        return max(0.0, value - amount)
    if value < 0.0:
        return min(0.0, value + amount)
    return 0.0