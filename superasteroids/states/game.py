"""Game Mode: one run, one field, and the frame order that arbitrates it.

The playing state owns what a MODE owns: the phase machine (level intro, then
playing; pause and game over are the app's to perform), the level flow, the
input, the HUD, and the literal frame order in ``update()``. Everything with a
better home has one:

  * ``states/field.py`` (``GameField``) owns the world - the twelve object
    lists, the craft, its arsenal, its score, its saucer tally, its level -
    and the VERBS every
    collision rule shares: asteroid impacts, saucer damage and death, missile
    shoot-downs, mine detonations, drop destruction, the saucer payout, ending
    the run, playing a cue. The questions a pass keeps asking the weapon in
    hand ("is the ring up?", "is the caster holding a power-5 well?") are field
    questions too.
  * ``states/passes/`` holds the collision passes, one module per subsystem:
    ``player_weapons``, ``missiles``, ``mines``, ``gravity_wells``,
    ``tesla``, ``enemy_fire``, ``craft_fate`` (the hull's own fatal contacts,
    which no weapon owns) and ``drops``. A pass is a plain function of
    ``(field, width, height)`` that answers with a verdict - ``False`` means
    "the craft is gone, Game Over has been asked for, stop the frame". The
    contract is spelled out in ``states/passes/__init__.py`` and enforced by
    ``tests/test_pass_contract.py``, along with the rule that only the frame
    order may call a pass at all.
  * Every weapon's, entity's and effect's own rules live with it (``weapons/``,
    ``entities/``, ``effects/``), the numbers they share live in
    ``constants/``, and the gameplay specification lives in
    ``docs/SuperAsteroids2.md``. This file is deliberately NOT where a rule is
    written down, which is why its docstring no longer recites a stage list:
    the rules moved out, so the descriptions have to look for them where they
    landed.

Two more slices have left for the same reason: the ``--debug`` cheat spawns
(``states/debug.py``) and the weapon slot hotkeys (``weapons/hotkeys.py``).

What is left is sequencing. The order below exists in exactly one place, in
code, because which pass runs first decides who survives - that is gameplay,
not plumbing, and a pass that could reorder it would split the rules across
files. The numbering matches ``update()`` during the playing phase:

  1. Movement, then cosmetics: the craft first (exhaust puffs only if it
     ACTUALLY thrust - an empty tank makes no smoke), then asteroids, player
     shots, saucers (drift plus their cadence shots), saucer shots, icons,
     pods, mines, mine shots, wells (lifetime tick), arcs (lifetime tick -
     they never move). HOMING MISSILES MOVE LAST
     on purpose: a rocket aims at where its prey will be this frame rather
     than where it was, and the thruster-loop sync cannot be decided until
     every missile has reported whether it still had fuel to burn.
     ``missiles.reacquire_lost_locks`` runs just before them - a lock is weapon
     state, not a collision. Then the particle field advances and prunes.
     ISSUE #13's FREEZE SITS INSIDE THIS STEP, not around it: the rocks,
     saucers, saucer shots, icons and pods are simply not moved while
     ``field.frozen`` is true, and everything else - the craft, the player's
     shots, the mines, the wells, the arcs, the missiles - flies exactly as if
     nothing had happened.
  2. ``gravity_wells.apply_pull``: the field bends trajectories, velocity only
     and never a brake. Wells keep pulling a frozen field on purpose: the pull
     is velocity, and velocity that has nowhere to go yet is what makes a
     frozen rock launch the moment time resumes.
  3. The two spawn clocks (powerup, then saucer) - SUSPENDED while the world is
     frozen, so a freeze cannot be spent waiting for a saucer to arrive - then
     the world's STOPWATCH ticks (issue #13: last of all, so the freeze holds
     the movers, the clocks and the sound loops for the same whole N frames,
     and the frame it runs out on is the frame the thaw's flash is painted on),
     then the arsenal's charge tick - all before the passes, so a beam that runs
     dry this frame is already down when its hits are resolved.
  4. ``player_weapons``: shots, then the beam, then the ring. Saucer armor
     damage and a kill's drop payout happen here, and so does the player
     shooting down their own missile.
  5. ``tesla.resolve_arcs``: a bolt strikes the hazards nearest its anchor,
     at most once per hazard per frame, then lingers purely as light.
  6. ``missiles.resolve_hits``: a warhead takes its target and itself.
  7. ``mines.resolve_interactions``: contacts, proximity arming, fuse expiry.
  8. ``gravity_wells.resolve_contacts``: whatever reached a crush core, then
     every expired well collapsing and shoving the survivors outward.
  9. ``mines.resolve_burst_hits``: the shrapnel a detonation just threw.
 10. ``enemy_fire.resolve_hostile_shots``: "HOSTILE FIRE!".
 11. ``craft_fate.resolve_craft_deaths``: the hull's two fatal contacts,
     deliberately last - every pass above got to settle its own claim on a
     contact before the bare collision rule applies.
 12. ``drops.collect_drops``: icons and fuel pods, grace notwithstanding.
 13. ``drops.resolve_asteroid_hits``: a drifting drop brushing a rock, out of
     grace only, and no "Hit" for the player.
 14. ``drops.steal_drops``: a saucer takes a drop; grace means nothing here.
 15. Level advance, when the last rock has left play.

Two properties worth knowing before editing that order. First, the phase
machine suspends EVERY clock during the level intro and while paused: the
intro holds ``LEVEL_INTRO_HOLD`` frames and fades over ``LEVEL_INTRO_FADE``,
with the field drawn frozen and the craft hidden. Second, ``_advance_level``
sweeps every transient object (particles, shots, drops, saucers, mines, wells,
missiles), while the score and both spawn clocks carry over - and the fuel tank
gets its level-end bonus on top of what it has, because a level start never
refills it.

The world's names on this class (``self._asteroids`` and friends) are
``_WorldView`` descriptors onto the field, so this file and the test suite read
one world rather than two copies of it.
"""

import random

import pygame

from superasteroids.entities import (PlayerCraft, spawn_level_asteroids,
                                     spawn_ufo)
from superasteroids.entities.powerup import spawn_timer_powerup
from superasteroids.effects.particles import spawn_thruster_puffs
from superasteroids.font_manager import render_text
from superasteroids.constants import (
    BLACK,
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_LEVEL_END_BONUS,
    FUEL_MAX_POWER_REGEN_PER_FRAME,
    FUEL_MAX_POWER_REGEN_POWER,
    HEADING_FONT_SIZE,
    LEVEL_1_ASTEROID_COUNT,
    LEVEL_ASTEROID_COUNT_INCREMENT,
    LEVEL_INTRO_FADE,
    LEVEL_INTRO_HOLD,
    MAX_WEAPON_POWER,
    NEWTONIAN_FRICTION,
    PLAYER_FRICTION,
    POWERUP_INTERVAL,
    TIME_FREEZE_LABEL_COLOR,
    UNLIMITED_FUEL_CONSUMPTION_PER_FRAME,
    UFO_MAX_ACTIVE,
    UFO_MIN_INTERVAL,
    UFO_MAX_INTERVAL,
    WHITE,
)
from superasteroids.hud import build_hud_data, draw_game_hud
from superasteroids.sound import (
    SFX_CANNON_BY_LEVEL,
    SFX_GRAVITY_WELL_ACTIVATED,
    SFX_LASER_BY_LEVEL,
    SFX_MINE_PULSE,
    SFX_MISSILE_LAUNCH,
    SFX_POWERUP_SPAWN,
    SFX_SHIELD_ACTIVATED,
    SFX_TESLA_ZAP,
    SFX_THRUSTERS,
    SFX_TIME_FREEZE_TICK,
    SFX_UFO,
    SPEECH_STOP,
)
# Direct submodule import (not ``from superasteroids.states import debug``):
# this module is itself imported by that package's __init__, and asking a
# half-initialised package for an attribute is how circular imports bite.
from superasteroids.states.debug import spawn_for_key as debug_spawn_for_key
from superasteroids.states.base import GameModeState
from superasteroids.states.field import GameField
# The Game Over screen's vocabulary, built here and handed over at the
# transition (see run_report). Imported from the module rather than the
# package: states/__init__ imports this file, and asking a half-initialised
# package for a name is how circular imports bite.
from superasteroids.states.game_over import build_game_over_report
from superasteroids.states.passes import (craft_fate, drops, enemy_fire,
                                          gravity_wells, mines, missiles,
                                          player_weapons, tesla)
from superasteroids.weapons import (Cannon, DEFAULT_WEAPON_NAME, GravityWells,
                                    HomingMissiles, Laser, RammingShield,
                                    ShrapnelMines, TeslaArcs, TimeFreezeWeapon,
                                    WeaponArsenal, WEAPON_TYPES,
                                    is_weapon_cycle_key, weapon_cycle_step,
                                    weapon_slot_for_key)


class _WorldView:
    """One name of the game state's world, stored on its ``GameField``.

    ``GameField`` (``states/field.py``) owns the twelve object lists, the
    craft, the arsenal, the score and the level - the shared world the verb
    docstrings talk about. Those same names stay readable AND writable on the
    state for two reasons that are both load-bearing: the collision passes that
    used to own them are still in this file (they leave one module at a time),
    and the suite is deliberately white-box - ``tests/conftest.py`` resets the
    world by ASSIGNING fresh lists to these very names, and hundreds of
    assertions read them back. A read-only view would break both, so the seam
    writes as well as reads while the field stays the one owner of the data.

    Every pass that moves to the field takes its share of these names with it,
    and each seam retires with the test file that last leaned on it.
    """

    def __init__(self, field_name: str):
        self._field_name = field_name

    def __get__(self, state, owner=None):
        if state is None:
            return self  # read on the class itself: hand back the descriptor
        return getattr(state._field, self._field_name)

    def __set__(self, state, value) -> None:
        setattr(state._field, self._field_name, value)


class GameState(GameModeState):

    LEVEL_1 = 1
    PHASE_INTRO = "intro"        # "BEGIN LEVEL N": frozen field, no controls
    PHASE_PLAYING = "playing"    # full simulation

    def __init__(self, app):
        super().__init__(app)
        # Asteroids to spawn for the CURRENT level. Level 1 is fixed at 5;
        # each advancement rolls +1 or +2 (the spec's random growth).
        self._asteroid_count = LEVEL_1_ASTEROID_COUNT
        # A brand-new game always starts with the default weapon at power 1
        # (spec: Powerups) - and owns nothing else. Weapon and power DO carry
        # over level advances, and since issue #2 an earned weapon is never
        # lost again: the arsenal keeps one slot per weapon type, and this is
        # the only arsenal a fresh game builds.
        width, height = app.screen.get_size()
        arsenal = WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)
        # Issue #20's --cheat: the whole rack at the top power level, before
        # the first frame. It is configured on the arsenal this state then
        # plays with - rather than handed out by a debug key - because that is
        # what keeps a cheat out of the RULES: the slot hotkeys, the TAB ring,
        # the charge meters, the HUD's icon row and every power-5 perk read an
        # arsenal they already understand. Nothing else in the game ever reads
        # the flag, so a cheated run cannot leak one into an honest run (and
        # ``to_game()`` builds a new state per run, which is the only way the
        # cheat ever reaches a game).
        if app.cheat_mode:
            arsenal.grant_all(MAX_WEAPON_POWER)
        # Issue #20's --no-fuel: the craft is handed a RATE rather than a flag,
        # because the tank's own rules (issue #8's warning bands, the thrusting
        # report that gates the exhaust and the thruster loop) all read one
        # number and none of them should have to know a command line exists.
        fuel_consumption = (UNLIMITED_FUEL_CONSUMPTION_PER_FRAME
                            if app.unlimited_fuel
                            else FUEL_CONSUMPTION_PER_FRAME)
        # Issue #22's --newtonian: the same rate-not-a-flag hand-off as the
        # fuel one above. The craft's friction is a number it already reads on
        # every coasting frame, and NEWTONIAN_FRICTION (1.0) means "nothing
        # decays". Craft-only on purpose: mines and missiles keep their own
        # tuned drag, so this configures the flight model, not the world.
        friction = NEWTONIAN_FRICTION if app.newtonian else PLAYER_FRICTION
        # Everything the simulation moves, draws and destroys - the object
        # lists, the craft, its arsenal, its score and the level - lives in
        # ONE world object (``states/field.py``) instead of in fourteen
        # attributes on this class. Built before anything below: the level
        # field spawns into it, and the spawn-safe-distance rule reads the
        # craft out of it.
        self._field = GameField(
            app=app,
            craft=PlayerCraft(width // 2, height // 2,
                              fuel_consumption_per_frame=fuel_consumption,
                              friction=friction),
            arsenal=arsenal,
            level=self.LEVEL_1)
        # The 30-second powerup counter runs ONLY in the playing phase and
        # deliberately survives level advances; a fresh game starts it at
        # full value (spec: Timers / Powerups). The 3-minute UFO counter
        # has the exact same persistence rule (spec: Enemy UFOs).
        self._powerup_timer = POWERUP_INTERVAL
        self._ufo_timer = random.randint(UFO_MIN_INTERVAL, UFO_MAX_INTERVAL)
        self._game_time_frames = 0  # active game time only (spec: Timers)
        # Keys physically held right now. Space is press-based for
        # activations but the HOLD state feeds the laser/shield drain.
        # Everything here is dropped in on_pause() so a stale physical key
        # cannot resume as if it had just been pressed - safer than trusting
        # pygame's key state across a focus change.
        self._held_keys: set = set()
        self._space_held = False
        self._phase = self.PHASE_INTRO
        self._intro_frame = 0
        # The time freeze's full-screen tint, painted once per window size and
        # re-tinted per frame (``_draw_time_freeze_flash``). None until the
        # first freeze needs one, so a run that never fires the weapon never
        # holds a screen-sized surface.
        self._flash_overlay = None
        self._asteroids = self._spawn_level_field(width, height)

    # ------------------------------------------------------- world (GameField)
    # This state's name for each part of the world it drives. Reads AND writes
    # land on ``self._field``; ``_WorldView`` explains why the seam exists.
    _asteroids = _WorldView("asteroids")
    _projectiles = _WorldView("projectiles")
    _ufo_projectiles = _WorldView("ufo_projectiles")
    _mines = _WorldView("mines")
    _mine_projectiles = _WorldView("mine_projectiles")
    _missiles = _WorldView("missiles")
    _wells = _WorldView("wells")
    _arcs = _WorldView("arcs")
    _powerups = _WorldView("powerups")
    _fuel_pods = _WorldView("fuel_pods")
    _ufos = _WorldView("ufos")
    _particles = _WorldView("particles")
    _craft = _WorldView("craft")
    _arsenal = _WorldView("arsenal")
    level = _WorldView("level")
    # ``score`` reads through but does not write through: the tracker is
    # re-tallied only by the verbs that count an action (see GameField.score),
    # so ``state._score = ...`` raises instead of quietly rewinding the game.
    _score = _WorldView("score")

    # This class deliberately holds no verb seams - no one-line ``_damage_ufo``
    # forwarding to ``self._field.damage_ufo`` for a test's convenience. The
    # kernel calls the field's verbs like any other caller, and so does the
    # suite. ``tests/test_kernel_seams.py`` keeps that rule from rotting back.

    # ------------------------------------------------------------ level flow

    def _spawn_level_field(self, width: int, height: int) -> list:
        # Speeds derive from self.level inside the factory (+0.3/level,
        # uncapped); the craft's spawn keeps the field 200px clear of it.
        return spawn_level_asteroids(
            self.level, self._asteroid_count, width, height,
            ship_position=(self._craft.x, self._craft.y),
        )

    def _advance_level(self) -> None:
        """All asteroids cleared -> next level (spec: Asteroids).

        Projectiles, powerup icons, UFOs, UFO projectiles, and every homing
        missile in flight all leave play (spec: Homing Missiles - "When a
        level ends, all homing missiles in play are removed from play"; and
        Enemy UFOs - "those UFOs are simply removed"), the
        craft returns to center facing up at v=0, an active laser/shield
        deactivates with its charge restored (spec), and the new level's
        field spawns under the intro sequence again. The powerup and UFO
        spawn timers and the score are NOT reset (spec: Timers / Scoring).
        """
        self.level += 1
        self._asteroid_count += random.randint(*LEVEL_ASTEROID_COUNT_INCREMENT)
        width, height = self.app.screen.get_size()
        self._craft.reset(width // 2, height // 2)
        # Level-end refuel (spec: Fuel): +FUEL_LEVEL_END_BONUS on top of
        # whatever the tank already has, clamped at FUEL_MAX. (reset() does
        # NOT refill the tank - the fuel has to carry over between levels.)
        self._craft.add_fuel(FUEL_LEVEL_END_BONUS)
        # Every object in play leaves with the level, cosmetic debris
        # included: the world knows its own list of lists (spec: "all
        # explosion particles, powerup icons, thruster exhaust circles,
        # projectiles, and enemy UFOs are removed"), so the sweep is the
        # field's - not a copy here that the next weapon must remember to grow.
        self._field.clear_objects()
        # Re-arming a still-held space bar would require a fresh press on
        # re-activation anyway, so the hold state is cleared as well.
        self._space_held = False
        # Every slot is swept, not just the one in hand: a holstered meter is
        # still a meter, and the level boundary is where charges come back.
        self._arsenal.reset_active()
        self._asteroids = self._spawn_level_field(width, height)
        self._phase = self.PHASE_INTRO
        self._intro_frame = 0

    # --------------------------------------------------------------- events

    def handle_events(self, events: list) -> None:
        for event in events:
            if event.type == pygame.KEYDOWN:
                # Which weapon slot this key draws, if any (issue #2). Cheap to
                # answer and it keeps the hotkey branch below out of the
                # debug-key catch-all.
                weapon_slot = weapon_slot_for_key(event.key)
                if event.key == pygame.K_ESCAPE:
                    self.app.to_pause()
                elif weapon_slot is not None:
                    # Switching is free and instant, and it never fires: the
                    # arsenal refuses an empty slot, so a hotkey for a weapon
                    # the craft has not earned does nothing at all (silently -
                    # sfx/README.md defines no "denied" cue to invent). A
                    # switch that DOES land says the weapon it drew out loud,
                    # and that announcement is the field verb's business: this
                    # branch must never learn how to name a weapon, because the
                    # TAB branch below asks the same field to do the same.
                    if self._phase == self.PHASE_PLAYING:
                        self._field.select_weapon_slot(weapon_slot)
                elif is_weapon_cycle_key(event.key):
                    # TAB (issue #6): the next EARNED slot comes to hand,
                    # wrapping, and Shift+TAB walks the same ring backwards.
                    # The cycle rule is the arsenal's (it owns slot
                    # selection) and which key means which direction is the
                    # hotkey table's; this branch only owns the gate and the
                    # direction lookup. Like a hotkey, a cycle never fires, an
                    # arsenal of one cycles to nothing, and both cases say
                    # nothing at all. The modifier mask comes off the event
                    # rather than
                    # ``pygame.key.get_mods()``, and it is only read once the
                    # key is known to be a cycling key.
                    if self._phase == self.PHASE_PLAYING:
                        self._cycle_weapon(event.key, event.mod)
                elif event.key == pygame.K_SPACE:
                    # Controls are dead during the intro (spec: Game Mode).
                    if self._phase == self.PHASE_PLAYING:
                        self._space_held = True
                        self._on_weapon_press()
                elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP):
                    self._held_keys.add(event.key)
                elif (self.app.debug_mode
                      and self._phase == self.PHASE_PLAYING):
                    self._handle_debug_key(event.key)
            elif event.type == pygame.KEYUP:
                self._held_keys.discard(event.key)
                if event.key == pygame.K_SPACE:
                    self._space_held = False
            elif event.type == pygame.WINDOWFOCUSLOST:
                # Keys released without focus never produced KEYUP events.
                self._held_keys.clear()
                self._space_held = False

    def on_pause(self) -> None:
        # The craft must not wake up "thrusting" or "firing" because a key
        # happened to be held when the pause key went down.
        self._held_keys.clear()
        self._space_held = False

    def run_report(self):
        """This run's numbers, for Game Over Mode (issue #9).

        Built HERE because this state is the only thing holding both halves of
        the answer: the ``GameField`` whose score, weapon tally and saucer
        count the report reads, and the run clock, which is a mode's own
        business (``build_hud_data`` is handed the same clock for the same
        reason). The app asks for it through ``GameModeState.run_report`` at
        the moment it replaces this state, which is also the last moment the
        numbers still exist - ``to_game()`` builds a whole new world.

        Returns a ``GameOverReport``; the type is named in
        ``states/game_over.py`` rather than in the signature to keep the
        mode-to-mode hand-off import-free.
        """
        return build_game_over_report(self._field, self._game_time_frames)

    def _cycle_weapon(self, key: int, mods: int) -> None:
        """Walk the arsenal's ring of EARNED slots one step, in whichever
        direction this press means.

        Which key means which direction is the hotkey table's question
        (``hotkeys.weapon_cycle_step``: bare TAB forward, Shift+TAB back), and
        which slots can be landed on - and what the switch says out loud - is
        the field's (``GameField.cycle_weapons``). This only connects the two,
        so neither the key binding nor the cycling rule ends up duplicated in
        the frame.

        A step of None means the press cycles in no direction - unreachable
        behind the caller's ``is_weapon_cycle_key`` gate, and worth answering
        with "nothing" rather than with a forward cycle if the gate and the
        table ever stop agreeing.
        """
        step = weapon_cycle_step(key, mods)
        if step is None:
            return
        self._field.cycle_weapons(step)

    def _on_weapon_press(self) -> None:
        """One space press: the cannon spawns projectiles, the charged
        weapons arm their beam/shield, the mine weapon drops a mine, the
        gravity-well weapon anchors a singularity, the missile weapon lights
        a rocket (or two), the tesla weapon casts a bolt, the freeze weapon
        stops the world.
        ONLY a successful activation records a shot (spec: "Weapon
        activation") - or plays its SFX: the firing sounds key off the
        same success, so a blocked press (projectile cap, charge below 20,
        mine cap reached, well cap reached) is silent and not counted.

        The recorded shot carries the weapon's TYPE name, which is what makes
        the Game Over screen's favorite/least-favorite pair answerable (issue
        #9) - this is the one place in the game that both knows a shot happened
        and knows who fired it, so it is the one place that says both. Issue
        #13's freeze is the one activation that is NOT a shot, and the weapon
        CLASS is what says so (``Weapon.COUNTS_AS_SHOT``), so the tally keeps
        its rule without this branch having to name a weapon.
        """
        weapon = self._arsenal.active
        if weapon.on_press(self._craft, self._press_target_list()):
            if weapon.COUNTS_AS_SHOT:
                self._score.record_shot(weapon.NAME)
            if isinstance(weapon, TimeFreezeWeapon):
                # The one weapon whose effect is not an object and not a list:
                # the world's own stopwatch takes the press from here, with the
                # duration off the weapon's own table (issue #13).
                self._field.freeze_time(weapon.freeze_frames)
            self._play_weapon_activation_sound()

    def _press_target_list(self) -> list:
        """The in-play list this press's cap is measured against.

        ``Weapon.on_press`` documents that each weapon knows which list it
        was handed: the mine cap counts live MINES, the well cap counts live
        WELLS, the cannon's in-flight cap counts PROJECTILES. This is the one
        place that decides who gets what, so the weapons themselves never
        have to reach into the game state."""
        weapon = self._arsenal.active
        if isinstance(weapon, ShrapnelMines):
            return self._mines
        if isinstance(weapon, GravityWells):
            return self._wells
        if isinstance(weapon, HomingMissiles):
            # The missile weapon has no in-play cap - its press gate is its
            # own reload timer - so it is handed the live-missile list purely
            # as the place to put what it launches.
            return self._missiles
        if isinstance(weapon, TeslaArcs):
            # Same contract as the missiles: the tesla gate is its reload,
            # and the live-arc list is only where the new bolt lands.
            return self._arcs
        if isinstance(weapon, TimeFreezeWeapon):
            # Nothing to cap and nowhere to put anything: the freeze's effect
            # is not an object, so the empty list IS the answer rather than a
            # placeholder (issue #13).
            return []
        return self._projectiles

    def _play_weapon_activation_sound(self) -> None:
        """The SFX for one successful activation (sfx/README.md): the
        cannon and laser each have a per-power-level shot; the shield, the
        gravity wells, and the homing missiles play one cue at any level."""
        weapon = self._arsenal.active
        if isinstance(weapon, Cannon):
            name = SFX_CANNON_BY_LEVEL[weapon.index()]
        elif isinstance(weapon, Laser):
            name = SFX_LASER_BY_LEVEL[weapon.index()]
        elif isinstance(weapon, RammingShield):
            name = SFX_SHIELD_ACTIVATED
        elif isinstance(weapon, GravityWells):
            name = SFX_GRAVITY_WELL_ACTIVATED
        elif isinstance(weapon, HomingMissiles):
            # One cue per LAUNCH, not per rocket: this hook runs once per
            # successful press, so a power-3+ salvo of two missiles is
            # automatically one sound and one shot (spec: Audio).
            name = SFX_MISSILE_LAUNCH
        elif isinstance(weapon, TeslaArcs):
            # One crack per CAST, whatever the bolt's target count: the same
            # once-per-press rule, for the same reason (spec: Audio).
            name = SFX_TESLA_ZAP
        elif isinstance(weapon, TimeFreezeWeapon):
            # The freeze says STOP the moment it lands (issue #13: "activation
            # should play a sound effect"). At the START, not at the end: the
            # word is the announcement that the world has just been told to
            # hold still, and the tick-tock loop ``_sync_sound_loops`` starts on
            # the first frozen frame to keep saying it. A frozen saucer, a
            # frozen rock and a frozen slug all obey, which is the only reading
            # of "STOP" that matches a screen that just stopped moving.
            name = SPEECH_STOP
        else:
            # The mine weapon has no activation cue of its own: its sounds
            # are the pulse/arm/detonate events the mines themselves make.
            return
        self._field.play(name)

    def _handle_debug_key(self, key: int) -> None:
        # --debug cheat keys (spec: "Debug option"). Only meaningful in Game
        # Mode - there is no craft (and no safe-distance anchor) anywhere
        # else - which is why handle_events owns the gate and this only passes
        # the word on. The spawns themselves (and the saucer cap and the
        # craft-clearance rule they share with the honest spawners) are in
        # states/debug.py.
        debug_spawn_for_key(self._field, key)

    # --------------------------------------------------------------- update

    def update(self) -> None:
        if self._phase == self.PHASE_INTRO:
            # Only the intro clock runs (spec: Timers - spawn/game timers
            # are suspended during the sequence). The ">" (not ">=") gives
            # the text exactly HOLD fully-opaque frames plus FADE fade
            # frames: the 120th draw is the fully-faded (alpha 0) frame,
            # and the phase flips on the 121st update.
            self._intro_frame += 1
            if self._intro_frame > LEVEL_INTRO_HOLD + LEVEL_INTRO_FADE:
                self._phase = self.PHASE_PLAYING
                # Controls (including any held keys/space) start fresh
                # after the intro: the craft was invisible, so nothing the
                # player may be holding can count as having been pressed.
                self._held_keys.clear()
                self._space_held = False
            # Nothing may be heard during the intro (no thrust, no UFOs,
            # no missiles - they all leave play on level advance): sync to
            # the empty set rather than letting a loop from the previous
            # level run on under the "BEGIN LEVEL N" text.
            self._sync_sound_loops(craft_thrusting=False)
            return

        self._game_time_frames += 1
        # Live window size keeps every wrap correct right after a resize
        # (the spec's "forced screen wrap" requirement).
        width, height = self.app.screen.get_size()
        thrusting, turning = self._craft_intents()
        # The craft reports whether it ACTUALLY thrust (a held key with an
        # empty tank does not count, spec: Fuel); that gates both the
        # exhaust puffs and the thruster sound loop.
        thrust_applied = self._craft.update(thrusting, turning, width, height)
        # Issue #8: the craft reports which fuel warning line this frame's
        # burn dropped under (it owns the tank, so it owns the crossing and
        # the cue's repeat-latching); the kernel is where cues get played,
        # through the field's one door. Empty on every frame that crossed
        # nothing, and at most one cue on a frame that did - the craft caps it
        # because SoundManager cuts a voice off when the next one starts.
        for cue in self._craft.fuel_warnings:
            self._field.play(cue)
        if thrust_applied:
            # Thruster exhaust (spec: Thrusters): every thrusting frame
            # ejects a random 2-3 puffs. After the craft's motion for this
            # frame, so puffs are emitted from where the ship IS - the
            # resulting one-frame offset is deliberate and unperceptible.
            # Purely cosmetic: no collision, no wrap.
            self._particles.extend(spawn_thruster_puffs(self._craft))
        elif self._field.hand_at_power(FUEL_MAX_POWER_REGEN_POWER):
            # Max-power perk of the weapon IN HAND: passive fuel regen when
            # not thrusting. Still keyed on the drawn weapon rather than on
            # "any slot somewhere in the arsenal at level 5" (issue #2) - a
            # perk you switched away from is a perk you are not using.
            self._craft.add_fuel(FUEL_MAX_POWER_REGEN_PER_FRAME)
        # Issue #13's Time freeze stops the world's MOTION, and only the motion
        # the ticket lists: the rocks, the saucers, the shots already in the air
        # on the saucers' side, the icons and the pods stand still. The craft,
        # the player's own shots, the mines, the wells, the arcs and the
        # missiles fly exactly as if nothing had happened - a freeze that held
        # the PLAYER still would be a death sentence rather than a weapon - and
        # a hostile slug already in flight stays lethal, so a freeze buys time
        # to shoot, not immunity.
        self._update_when_unfrozen(self._asteroids, width, height)
        for projectile in self._projectiles:
            projectile.update(width, height)
        self._update_when_unfrozen(self._ufo_projectiles, width, height)
        self._update_saucers(width, height)
        self._update_when_unfrozen(self._powerups, width, height)
        self._update_when_unfrozen(self._fuel_pods, width, height)
        for mine in self._mines:
            mine.update(width, height)
        # The "scanning" pulse is a one-shot every 120 frames per mine
        # (NOT a continuous loop - spec: sfx/README). Fire on the first
        # frame of each pulse cycle for non-activated mines only.
        for mine in self._mines:
            if not mine.activated and mine.pulse_onset:
                self._field.play(SFX_MINE_PULSE)
                break  # one pulse sound per frame is plenty
        for projectile in self._mine_projectiles:
            projectile.update(width, height)
        for well in self._wells:
            # Lifetime tick + vortex spin. The collapse itself waits for the
            # well contact pass later in the frame, so a well that dies this
            # frame still gets to eat whatever reached its core first.
            well.update(width, height)
        for arc in self._arcs:
            # Bolts never move (and so never wrap): this tick only ages the
            # light show. STRIKING is the tesla pass's job below - a bolt
            # cast between frames is aged once, then fired, so it is exactly
            # one frame old by its own damage, like every other object is
            # one frame old by its own collisions.
            arc.update(width, height)
        # Homing missiles move LAST among the movers: a rocket
        # aims at the lead point AHEAD of its prey (recomputed this frame)
        # rather than where the prey was when the frame started, and the
        # shared thruster loop below cannot be decided until every missile
        # has reported whether it still had fuel to burn.
        missiles.reacquire_lost_locks(self._field, width, height)
        for missile in self._missiles:
            # The rocket is not frozen, but a frozen rock still CARRIES its
            # velocity, and steering at the lead point of something that is not
            # going anywhere would orbit it forever: the flag collapses the aim
            # onto the target's own position (entities/missile.py).
            missile.update(width, height,
                           targets_frozen=self._field.frozen)
            if missile.thrusting:
                # "A thruster on the back with the same visual effects ... as
                # the player's ship": the same exhaust factory, firing off the
                # missile's own tail instead of the craft's base.
                self._particles.extend(
                    spawn_thruster_puffs(missile, missile.rear_offset))
        self._sync_sound_loops(thrust_applied)
        # Cosmetic particles keep advancing until their alpha fades to 0;
        # Particle.update() reports its own fade-out, so a filter is the
        # whole cleanup. (No width/height: particles do not wrap.)
        self._particles = [p for p in self._particles if p.update()]
        # Step 2 of the frame order: the wells bend the field (velocity only
        # - the motion itself shows up on the next movement step).
        gravity_wells.apply_pull(self._field, width, height)
        # Issue #13: the spawn clocks wait with the world, so a freeze cannot be
        # spent waiting for a saucer to arrive (docs/time_freeze.md).
        if not self._field.frozen:
            self._tick_powerup_timer(width, height)
            self._tick_ufo_timer(width, height)
        # Issue #13: the world's stopwatch ticks LAST of the world's own clocks,
        # so a freeze of N frames holds the movers (step 1), the spawn clocks and
        # the sound loops for the same N whole frames. Nothing is played here:
        # the crossing re-arms the thaw's flash inside the stopwatch (which owns
        # that overlay), and the freeze's spoken word was spent at the press.
        self._field.time_freeze.update()
        # Charge drain/recharge before collision passes so a beam that
        # depletes this frame is already down when it is (not) resolved. The
        # whole arsenal ticks: the weapon in hand drains or recharges, and the
        # holstered ones recharge (issue #2 - switching back to a weapon must
        # never land on a meter that froze when you put it down).
        self._arsenal.update(self._space_held)

        if not player_weapons.resolve_projectile_hits(self._field, width,
                                                      height):
            return  # friendly fire already took us to Game Over
        player_weapons.resolve_laser_hits(self._field, width, height)
        player_weapons.resolve_shield_hits(self._field, width, height)
        # Tesla bolts resolve with the other player weapons (their damage IS
        # a player hit, drops and score included) but before the warheads,
        # so a bolt and a rocket competing for one rock are arbitrated here.
        tesla.resolve_arcs(self._field, width, height)
        if not missiles.resolve_hits(self._field, width, height):
            return  # a missile caught its own ship; Game Over already ran
        if not mines.resolve_interactions(self._field, width, height):
            return  # mine friendly fire already took us to Game Over
        if not gravity_wells.resolve_contacts(self._field, width, height):
            return  # a well crushed the craft; Game Over already triggered
        if not mines.resolve_burst_hits(self._field, width, height):
            return  # mine burst friendly fire already took us to Game Over
        if not enemy_fire.resolve_hostile_shots(self._field, width, height):
            return  # hostile fire already took us to Game Over
        if craft_fate.resolve_craft_deaths(self._field, width, height):
            return  # a rock or a saucer closed in; Game Over already ran
        drops.collect_drops(self._field, width, height)
        drops.resolve_asteroid_hits(self._field, width, height)
        drops.steal_drops(self._field, width, height)
        if not self._asteroids:
            self._advance_level()

    def _tick_powerup_timer(self, width: int, height: int) -> None:
        """The 30-second spawn clock (frames, paused with the game)."""
        self._powerup_timer -= 1
        if self._powerup_timer <= 0:
            self._powerup_timer = POWERUP_INTERVAL
            self._powerups.append(spawn_timer_powerup(
                width, height, (self._craft.x, self._craft.y),
                self._asteroids))
            self._field.play(SFX_POWERUP_SPAWN)

    def _tick_ufo_timer(self, width: int, height: int) -> None:
        """The 3-minute spawn clock (frames, paused with the game).

        Persists across level advances; only a brand-new game starts it
        fresh (spec: Enemy UFOs). An expiration at the 3-UFO cap does NOT
        carry over - the timer just restarts, as the spec requires. The
        UFO hum loop that follows a spawn is not started here: the
        per-frame loop sync in update() picks up the new UFO next frame.
        """
        self._ufo_timer -= 1
        if self._ufo_timer > 0:
            return
        self._ufo_timer = random.randint(UFO_MIN_INTERVAL, UFO_MAX_INTERVAL)
        if len(self._ufos) >= UFO_MAX_ACTIVE:
            return  # at cap: reset only, no spawn (spec)
        # The saucer's armor, drift and shot quality are all fixed by the
        # level it is born on (issue #3) - see entities/ufo.py.
        self._ufos.append(spawn_ufo(
            width, height, (self._craft.x, self._craft.y), self.level))

    def _sync_sound_loops(self, craft_thrusting: bool) -> None:
        """Reconcile the continuous SFX with the simulation (spec: Sound):
        the thruster loop sounds while the craft thrusts OR while any homing
        missile is STILL BURNING FUEL (one shared sample, so a salvo and a
        ship burning together still make exactly one loop; a spent missile
        coasts silently - spec: homing_missiles_enhancements.md), the UFO hum
        only while at least one UFO is active (it keeps going while several
        UFOs remain and stops when the last one is destroyed).

        The app clears the loop set on every pause / game-over / mode
        transition, so this per-frame call is also what re-establishes it
        after a resume. The manager only starts/stops on set CHANGES, so
        calling it every frame is cheap and cannot re-stutter a running
        loop.
        """
        wanted: set = set()
        if self._ufos:
            wanted.add(SFX_UFO)
        # Issue #13: the world's own clock while it is stopped. A LOOP rather
        # than a cue per frame - the manager starts and stops a loop on set
        # CHANGES only, so one sample covers a three-second freeze and an
        # eight-second one identically, and it cannot stutter.
        if self._field.frozen:
            wanted.add(SFX_TIME_FREEZE_TICK)
        # "Any missile in play" is no longer "any missile burning": since the
        # fuel limit, a missile may be in play yet done burning, so the loop
        # keys on the per-missile thrust flag instead.
        if craft_thrusting or any(missile.thrusting
                                  for missile in self._missiles):
            wanted.add(SFX_THRUSTERS)
        self.app.sound.set_active_loops(frozenset(wanted))

    # ------------------------------------------------------------- freezing

    def _update_when_unfrozen(self, objects: list,
                              width: int, height: int) -> None:
        """Advance ``objects`` unless issue #13's freeze is holding them.

        Skipping the tick IS the freeze for these entities: they own nothing but
        motion and wrap, so a skipped frame is a rock that has not moved. Their
        velocities, fuses and lifetimes are untouched - which is why a well's
        pull still accumulates on a frozen rock (step 2 of the frame order) and
        why a mine's fuse keeps burning: the freeze stops MOTION, not every
        clock in the world."""
        if self._field.frozen:
            return
        for obj in objects:
            obj.update(width, height)

    def _update_saucers(self, width: int, height: int) -> None:
        """Drift the saucers and let the ready ones shoot.

        Both halves stop with the freeze (issue #13): a stopped saucer neither
        moves nor fires. The fire timer is part of ``ufo.update``, so it waits
        with the saucer rather than burning down behind the freeze: a saucer
        that was mid-cadence when the world stopped resumes mid-cadence instead
        of getting a free reload out of the pause. One consequence worth
        knowing - a saucer that was ALREADY due to fire is still due the moment
        the world moves again, so it shoots on the first unfrozen frame (which
        ``test_a_frozen_saucer_should_fire_the_frame_the_world_thaws`` pins).
        The shots a saucer DID make before the freeze are a different
        question - those keep flying, because a hostile slug in the air is
        still a bullet.
        """
        if self._field.frozen:
            return
        for ufo in self._ufos:
            ufo.update(width, height)
            # Hostile shots land in the enemy projectile list, where the
            # UFO-projectile pass of the frame order arbitrates their hits.
            if ufo.fire_ready:
                self._ufo_projectiles.append(ufo.fire_toward(
                    self._craft.x, self._craft.y, width, height))

    # ----------------------------------------------------------------- view

    def _craft_intents(self) -> tuple:
        """Decode held keys into (thrusting, turning). Both rotation keys
        held = straight (they cancel); the craft only ever sees booleans
        and an integer, never key codes."""
        turning = 0
        if pygame.K_LEFT in self._held_keys:
            turning -= 1
        if pygame.K_RIGHT in self._held_keys:
            turning += 1
        return (pygame.K_UP in self._held_keys, turning)

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill(BLACK)
        # Starfield first: it underlies every mode's content (spec).
        self.app.starfield.draw(screen)
        for asteroid in self._asteroids:
            asteroid.draw(screen)
        if self._phase == self.PHASE_PLAYING:
            for powerup in self._powerups:
                powerup.draw(screen)
            for pod in self._fuel_pods:
                pod.draw(screen)
            for ufo in self._ufos:
                ufo.draw(screen)
            for projectile in self._projectiles:
                projectile.draw(screen)
            for projectile in self._ufo_projectiles:
                projectile.draw(screen)
            for mine in self._mines:
                mine.draw(screen)
            for projectile in self._mine_projectiles:
                projectile.draw(screen)
            for missile in self._missiles:
                missile.draw(screen)
            for well in self._wells:
                well.draw(screen)
            for arc in self._arcs:
                arc.draw(screen)
            # Debris and exhaust over the field, under the craft and beam:
            # an explosion reads as happening IN the world the craft flies
            # through, not on top of the player's own ship. (The list is
            # always empty during the intro - level advance sweeps it and
            # nothing emits while the field is frozen - so the
            # PHASE_PLAYING guard exists to document that invariant.)
            for particle in self._particles:
                particle.draw(screen)
            # Only the weapon in hand draws itself (a holstered beam or ring
            # is not firing, and a shield that is not drawn is not real).
            self._arsenal.active.draw(screen, self._craft)
            self._craft.draw(screen)
        draw_game_hud(screen, build_hud_data(
            self._field,
            sound_on=self.app.sound_on,
            game_time_frames=self._game_time_frames))
        # Last, and over the HUD: issue #13 asks for "the screen" to flash, and
        # a tint that stops short of the score readout is a rectangle rather
        # than a blink. It draws nothing at all on the frames that have no
        # flash to draw, so the cost is the freeze's two 30-frame fades and
        # nothing on every other frame of the run.
        self._draw_time_freeze_flash(screen)
        if self._phase == self.PHASE_INTRO:
            self._draw_level_intro(screen)

    def _draw_time_freeze_flash(self, screen: pygame.Surface) -> None:
        """The freeze tint (issue #13), at the alpha the stopwatch owns - the
        same overlay at both ends of the effect.

        A per-surface alpha rather than an SRCALPHA fill: the overlay is one
        flat colour, so pygame can composite it whole instead of writing a
        screen's worth of pixels every frame of a 30-frame fade. It is also
        built once and kept, because a 1080p freeze is thirty of these blits
        and a plain local would allocate a screen's worth of pixels at each
        one; a resize is the only event that can make the kept one the wrong
        shape.
        """
        alpha = self._field.time_freeze.flash_alpha
        if alpha <= 0:
            return
        size = screen.get_size()
        if (self._flash_overlay is None
                or self._flash_overlay.get_size() != size):
            self._flash_overlay = pygame.Surface(size)
            self._flash_overlay.fill(TIME_FREEZE_LABEL_COLOR)
        self._flash_overlay.set_alpha(alpha)
        screen.blit(self._flash_overlay, (0, 0))

    def _draw_level_intro(self, screen: pygame.Surface) -> None:
        # Full opacity during the hold, then a linear per-frame fade
        # (spec: "hold for 90 frames, then fade out over 30 frames").
        fade_progress = self._intro_frame - LEVEL_INTRO_HOLD
        if fade_progress < 0:
            alpha = 255
        else:
            alpha = int(255 * max(0.0, 1.0 - fade_progress / LEVEL_INTRO_FADE))
        surface = render_text(f"BEGIN LEVEL {self.level}",
                              HEADING_FONT_SIZE, WHITE)
        if alpha < 255:
            surface.set_alpha(alpha)
        width, height = screen.get_size()
        screen.blit(surface,
                    surface.get_rect(center=(width // 2, height // 2)))
