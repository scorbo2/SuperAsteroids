"""The world Game Mode simulates: every object in play, and the verbs that
change them.

The game state's collision passes never talk to each other - they talk to
*this*. Every pass that can destroy something ends up calling one of the verbs
below (``apply_asteroid_impact``, ``damage_ufo``/``destroy_ufo``,
``destroy_missile``, ``detonate_mine``, ``destroy_drop``, plus the payout a
downed saucer pays), and each of those verbs is shared by three to five passes:
a mine, a warhead, a beam, a shield ram, an enemy slug, a drifting rock and a
singularity can all destroy a fuel pod, and exactly ONE of them may make the
destruction sound. That shared kernel was the only real coupling inside the old
2,223-line ``states/game.py``, so it has a single owner here - including the
"the ``ValueError`` guard matters" idempotence rule every one of them depends
on (several passes may reach the same object in one frame).

The weapon in hand is part of the world too, so the three verbs that change it
(``select_weapon_slot``, ``cycle_weapons``, ``acquire_weapon``) live here for the
same reason: they are the only way to change hands, and the spoken weapon name
that goes with a real switch is part of that event.

So is the world's own stopped clock (issue #13): ``frozen`` reads it and
``freeze_time`` / ``cancel_time_freeze`` are its only two doors. It sits HERE
rather than on the weapon that fired it because a freeze has to outlive a weapon
switch - the ticket allows the player to change hands mid-freeze, and a holstered
weapon has no frame in which to count.

What deliberately stays in the game state: the frame order (which pass runs
first decides who survives, so that pipeline belongs in one readable place and
nowhere else), the level flow, the input, and the HUD. This is the same split
``entities/mine.py`` and ``entities/gravity_well.py`` document from the other
side: an entity carries its own state, its owner arbitrates, and the shared
world changes through named verbs rather than from whichever pass happened to
notice the collision.

The raw lists are public because the state still moves and draws them object by
object; new code should prefer a verb, or one of the fresh read-only views
(``drops``, ``all_projectiles``), over reaching into a list. As the passes move
in here one module at a time, the views - not the lists - are what they should
read.
"""

import math
import random
from typing import Optional, Type

from superasteroids.constants import (
    ASTEROID_MIN_RADIUS_FOR_SPLIT,
    FUEL_POD_DROP_CHANCE,
    GRAVITY_WELL_SELF_IMMUNE_POWER,
    MINE_BURST_ANGLES,
    MINE_BURST_PROJECTILE_DISTANCE,
    MINE_LEVEL_SPECS,
    MINE_SELF_IMMUNE_POWER,
    MISSILE_SELF_IMMUNE_POWER,
    POWERUP_DROP_CHANCES,
    UFO_DAMAGE_STANDARD,
    UFO_DROP_COUNT_RANGE,
    UFO_DROP_POWERUP_CHANCE,
    UFO_DROP_SPREAD_RADIUS,
)
from superasteroids.entities import (CannonProjectile, PlayerCraft,
                                     TimeFreeze, spawn_drop_powerup,
                                     spawn_fuel_pod)
from superasteroids.effects.particles import (spawn_destruction_explosion,
                                              spawn_mine_detonation,
                                              spawn_split_explosion,
                                              spawn_ufo_explosion)
from superasteroids.position_utils import wrap_around
from superasteroids.score import ScoreTracker
from superasteroids.sound import (
    SFX_ASTEROID_DESTROYED,
    SFX_ASTEROID_SPLIT,
    SFX_MINE_DETONATE,
    SFX_POWERUP_DESTROYED,
    SFX_POWERUP_SPAWN,
    SFX_UFO_DESTROYED,
)
from superasteroids.weapons import (ChargedWeapon, GravityWells,
                                    HomingMissiles, RammingShield,
                                    ShrapnelMines, WeaponArsenal,
                                    weapon_voice)


class GameField:
    """Everything in play, the craft flying among it, and its weapon arsenal.

    Built by ``GameState.__init__`` for a brand-new game and never rebuilt: a
    level advance sweeps this object's lists (``clear_objects``) rather than
    replacing it, exactly as it never rebuilds the craft.
    """

    def __init__(self, app, craft: PlayerCraft, arsenal: WeaponArsenal,
                 level: int = 1):
        self.app = app
        self.craft = craft
        self.arsenal = arsenal
        self.level = level
        self._score = ScoreTracker()
        # Saucers the player destroyed this run (issue #9). Lives beside the
        # score because it follows the same lifetime rule: it survives every
        # level advance and dies with the game.
        self._ufo_kills = 0
        self.asteroids: list = []
        self.projectiles: list = []
        # Enemy shots live in a SEPARATE list from the player's: their
        # collision rules (no score, no enemy friendly-fire, shield-blocked)
        # differ, and two passes keep both rule sets flat.
        self.ufo_projectiles: list = []
        self.mines: list = []
        self.mine_projectiles: list = []
        # Homing missiles (the sixth weapon) ride their own list too: they
        # are neither projectiles (no travel budget, no grace-based firing
        # rules) nor mines (no fuse), and every pass that can shoot one down
        # needs to see them all.
        self.missiles: list = []
        # Gravity wells (the fifth weapon) ride their own list, exactly like
        # mines: the press-time cap is over live WELLS, and the objects they
        # shove are everybody else's.
        self.wells: list = []
        # Tesla arcs (the seventh weapon) ride their own list for the same
        # reason again: the press gate feeds this list, and a bolt is neither
        # a projectile (it never travels) nor a weapon effect of the craft
        # (it outlives a weapon switch). They are also the only objects in
        # the world that damage on RESOLVE rather than on contact.
        self.arcs: list = []
        self.powerups: list = []
        # Fuel pods (spec: Fuel) share the powerup icons' drift, grace and
        # whole collision matrix, so they ride in a parallel list and the
        # collision passes read both through ``drops``.
        self.fuel_pods: list = []
        self.ufos: list = []
        # Cosmetic-only particles (explosion debris, thruster puffs). They
        # have no collision role, so they are a simple last-in list and get
        # swept at the same point as every other transient object
        # (spec: Game Mode - level advancement).
        self.particles: list = []
        # Issue #13's stopwatch. Not a thirteenth list: it has no objects to
        # hold, and it is not swept with the others - a level boundary CANCELS
        # it (``clear_objects``) rather than clearing it, because "the world was
        # stopped" is not something the next level may inherit.
        self.time_freeze = TimeFreeze()

    # ----------------------------------------------------------------- reading

    @property
    def frozen(self) -> bool:
        """Is the world stopped right now (issue #13's Time freeze)?

        The frame's motion rules ask this and nothing else - which objects keep
        moving is ``states/game.py``'s business, one object at a time. Read-only
        for the reason ``score`` is: the countdown belongs to the stopwatch and
        to the verbs below, not to whichever pass noticed the freeze.
        """
        return self.time_freeze.frozen

    @property
    def score(self) -> ScoreTracker:
        """Shots (total and per weapon), hits and the nickname - written only
        by the verbs that count a player action (``apply_asteroid_impact``) and
        by the state's press routing. Read-only here so a pass cannot quietly
        re-tally itself."""
        return self._score

    @property
    def ufo_kills(self) -> int:
        """Saucers the player put in the ground this run (issue #9).

        Written only by ``destroy_ufo``, which is where every player weapon
        reaches a saucer - including a gravity well's crush, which is a player
        weapon by any reading of the word. A level advance does NOT add to it:
        ``clear_objects`` blanks the saucer list without going through the
        verb, which is how the ticket's "a saucer removed at the end of a level
        does not count" rule comes for free rather than as a flag every caller
        has to remember to pass.

        Read-only for the same reason ``score`` is: the tally belongs to the
        verb that performs the kill, and a pass able to re-tally it is a pass
        that will.
        """
        return self._ufo_kills

    @property
    def drops(self) -> list:
        """Every drifting drop (powerup icons + fuel pods) as ONE fresh
        concatenation. The two kinds share drift, grace, and the whole
        collision matrix (spec: Fuel), so the collision passes read this view.
        It documents, rather than owns, the data: mutations always go through
        the backing lists (``destroy_drop``, the collection pass, the
        level sweep), never through this list."""
        return self.powerups + self.fuel_pods

    @property
    def all_projectiles(self) -> list:
        """Every projectile in flight, whoever fired it.

        The three lists are kept apart only because their HIT rules differ
        (a player shot scores, an enemy slug does not, a mine burst detonates
        the next mine). Anything that merely asks "is anything flying near
        me" - the mine's proximity fuse, say - wants all three and should not
        have to know that.
        """
        return self.projectiles + self.ufo_projectiles + self.mine_projectiles

    # ------------------------------------------------- what is in hand right now

    def firing_effect(
            self,
            weapon_type: Type[ChargedWeapon]) -> Optional[ChargedWeapon]:
        """The charged weapon of ``weapon_type`` in hand AND firing, else None.

        Returning the weapon rather than a bare bool is deliberate: every
        caller then needs the beam's length or the ring's radius off the same
        object it tested, and "the active weapon is a firing shield" stops
        being a fact the caller has to remember while it reaches for
        ``shield_radius``.
        """
        weapon = self.arsenal.active
        if isinstance(weapon, weapon_type) and weapon.firing:
            return weapon
        return None

    def raised_shield(self) -> Optional[RammingShield]:
        """The ramming ring in hand, or None when nothing is raised right now.

        "Nothing penetrates it" is asked of seven different passes (the ring's
        own ramming, hostile fire, mine contact, mine bursts, warheads, crush
        cores, craft deaths), which is precisely why the question lives here
        rather than as seven copies of the same ``isinstance`` dance - each of
        which then needed the ring's radius or bounce divisor off the same
        object it had just tested.
        """
        return self.firing_effect(RammingShield)

    def hand_at_power(self, required_power: int) -> bool:
        """Is the weapon IN HAND at ``required_power`` or better?

        Every power-5 perk in the game is keyed on the weapon in hand, NOT on
        "any slot somewhere in the arsenal at level 5" (issue #2): a perk you
        switched away from is a perk you are not using, and drawing a
        different weapon hands whatever you were immune to its teeth back.
        """
        return self.arsenal.active.power() >= required_power

    def perk_active(self, weapon_type: Type, required_power: int) -> bool:
        """Is the weapon IN HAND of ``weapon_type`` AND at ``required_power``?
        The shape of all three own-weapon immunity rules."""
        return (isinstance(self.arsenal.active, weapon_type)
                and self.hand_at_power(required_power))

    def craft_is_immune_to_own_missiles(self) -> bool:
        """The power-5 perk of the sixth weapon: the player's own missiles
        pass through the ship harmlessly."""
        return self.perk_active(HomingMissiles, MISSILE_SELF_IMMUNE_POWER)

    def craft_is_immune_to_own_wells(self) -> bool:
        """The power-5 perk of the fifth weapon: a level-5 well no longer
        reaches the ship that cast it."""
        return self.perk_active(GravityWells, GRAVITY_WELL_SELF_IMMUNE_POWER)

    def craft_is_immune_to_own_mine_blasts(self) -> bool:
        """The power-5 perk of the fourth weapon: its own burst shots pass
        through the ship that dropped the mines."""
        return self.perk_active(ShrapnelMines, MINE_SELF_IMMUNE_POWER)

    # ------------------------------------------------------------------- sound

    def play(self, sound_name: str) -> None:
        """One gameplay cue (sfx/README.md), through the app's manager.

        One door on purpose: "how MANY times did that event make noise" is a
        load-bearing question in this codebase (a salvo of two rockets is one
        launch cue; a mine reached by three passes in one frame is one
        detonation), and the suite's ``FakeApp`` answers it with a plain list.
        """
        self.app.sound.play(sound_name)

    def game_over(self, special_message: Optional[str] = None) -> None:
        """Ask the app to end the run (and say why, on the Game Over screen).

        The REQUEST always comes from a pass, because only a pass can see
        enough of the field to know the craft is doomed - but the DECISION
        is the app’s, so the kernel forwards and nothing else in the world
        layer ever reaches into `Game.to_game_over` itself.
        """
        self.app.to_game_over(special_message=special_message)

    # ------------------------------------------------------ changing weapons
    # The three verbs below are the ONLY way anything outside
    # ``weapons/arsenal.py`` changes which weapon is in hand, because the
    # spoken name is part of the event and not an optional extra: a switch
    # nobody voiced is a bug nobody hears. Each one is a thin wrapper over the
    # arsenal (which owns the rules - an empty slot is refused, a cycle skips
    # what was never earned), and the arsenal itself stays ignorant of sound
    # exactly like every other part of the world layer.

    def select_weapon_slot(self, index: int) -> None:
        """Put the weapon in arsenal slot ``index`` in hand, and say its name.

        ``index`` is the hotkey's slot number, and the arsenal's own refusal
        rule applies: an empty or nonexistent slot changes nothing at all,
        voice included.
        """
        previous = self.arsenal.active.NAME
        self.arsenal.select(index)
        self._announce_hand(previous)

    def cycle_weapons(self, step: int) -> None:
        """Walk the EARNED slots ``step`` positions around the ring (TAB is +1,
        Shift+TAB is -1) and voice whatever came to hand.

        The direction branch lives here rather than at the key handler so the
        two cycling keys cannot drift into voicing one direction and not the
        other. Which slots are landable is the arsenal's business.
        """
        previous = self.arsenal.active.NAME
        if step < 0:
            self.arsenal.cycle_backward()
        else:
            self.arsenal.cycle_forward()
        self._announce_hand(previous)

    def acquire_weapon(self, weapon_name: str) -> None:
        """A powerup icon of ``weapon_name`` reached the craft: grow the
        arsenal, draw the icon's weapon, and voice it (issue #2).

        This is the rule the pickup is NOT allowed to break: the collection cue
        and the spoken name are two separate sounds and BOTH play (the icon is
        the event, the weapon name is the information), so this never replaces
        ``SFX_POWERUP_COLLECTED`` - the caller still plays it.
        """
        previous = self.arsenal.active.NAME
        self.arsenal.acquire(weapon_name)
        self._announce_hand(previous)

    def _announce_hand(self, previous_name: str) -> None:
        """Say the name of the weapon in hand - but only if the hand changed.

        Every switch in the game shares this "did the TYPE change?" test, and
        the cases it has to get right are all real gameplay:

          * a hotkey for a slot that was never earned: the arsenal refuses the
            selection, the hand is unchanged, silence;
          * re-pressing the digit already in hand: no-op, silence;
          * TAB with an arsenal of one: it cycles to itself, silence;
          * an icon of the weapon already in hand: that is a power boost, not a
            switch - the player hears the pickup cue and no spoken name.

        A type with no recorded clip is silent rather than an error (see
        ``weapons/catalogue.py::weapon_voice``).
        """
        weapon_name = self.arsenal.active.NAME
        if weapon_name == previous_name:
            return
        voice = weapon_voice(weapon_name)
        if voice is not None:
            self.play(voice)

    # ------------------------------------------------------------- level sweep

    def clear_objects(self) -> None:
        """Level advancement: every object in play leaves it (spec: Game Mode -
        "all explosion particles, powerup icons, thruster exhaust circles,
        projectiles, and enemy UFOs are removed").

        The whole sweep lives with the lists it sweeps: when the next weapon
        adds a list, this is the only line it has to grow by. A level boundary
        that forgets one leaks the last level's hazards into the next one.
        ``asteroids`` is cleared here too even though the caller immediately
        spawns the new field - nothing from the level just left may survive
        the boundary. The powerup/UFO spawn clocks and the score are
        deliberately NOT here: they persist across levels (spec: Timers /
        Scoring) - and neither is the saucer tally, which is why sweeping this
        list is not the same thing as a kill (issue #9).
        """
        self.asteroids = []
        self.projectiles = []
        self.ufo_projectiles = []
        self.mines = []
        self.mine_projectiles = []
        self.missiles = []
        self.wells = []
        self.arcs = []
        self.powerups = []
        self.fuel_pods = []
        self.ufos = []
        self.particles = []
        # And the stopped clock with it: the next level starts moving. No cue
        # and no flash - a freeze the boundary ate is not an event the player
        # heard happen (``TimeFreeze.cancel``).
        self.cancel_time_freeze()

    # ---------------------------------------------------------- frozen world

    def freeze_time(self, frames: int) -> None:
        """Stop the world for ``frames`` frames (issue #13's Time freeze).

        The duration is handed in rather than read off a table because the
        weapon owns its own numbers (``weapons/time_freeze.py``) and this verb
        owns only "the world is stopped". Re-arming an already-frozen world
        restarts the countdown instead of stacking: it costs the whole
        cooldown again, so it is never free, and a player can predict it.

        No cue here: the freeze's word is part of the PRESS, so the kernel
        plays it in its activation-sound hook alongside every other weapon's
        cue, and the tick-tock loop is the frame's sound sync's business while
        ``frozen`` is true. What this verb does light is the flash, at both
        ends of the freeze (``TimeFreeze`` owns that overlay).
        """
        self.time_freeze.begin(frames)

    def cancel_time_freeze(self) -> None:
        """Start the world moving again, silently: what a level boundary owes
        the next level (``clear_objects``).

        A weapon switch deliberately does NOT - the ticket allows a freeze to
        be carried across one, which is exactly why the stopwatch lives on the
        field instead of on the weapon in hand. A brand-new run needs neither
        door: it builds a whole new field, stopwatch included.
        """
        self.time_freeze.cancel()

    # ------------------------------------------------------- asteroid impacts

    def apply_asteroid_impact(self, asteroid, score: bool,
                              destroy_outright: bool,
                              impact_point: tuple) -> list:
        """Resolve one asteroid being hit. Returns its replacement children.

        ``score`` records a player "Hit" - player weapons only (spec:
        Scoring; powerup impacts and UFO-projectile impacts pass False).
        ``destroy_outright`` (laser/shield power 3) skips the split rules
        entirely. ``impact_point`` is the contact point the debris bursts
        from - the spec wants particles to "spread out from the point where
        the collision occurred", not from the rock's center. (The powerup
        drop, if the roll succeeds, still spawns at the rock's own
        position: the rock "has" it, whatever touched it.) EVERY split and
        destruction event rolls the level-based powerup drop chance
        (spec: Powerups) AND the flat fuel pod drop chance (spec: Fuel) -
        and plays the spawn cue, whoever (or whatever) delivered the hit,
        since the sfx README defines those sounds by the EVENT (a spawn /
        a split / a destruction), not the cause.

        (``score`` is the caller's flag; ``self.score`` is the tracker.)
        """
        if score:
            self._score.record_hit()
        if destroy_outright or asteroid.radius < ASTEROID_MIN_RADIUS_FOR_SPLIT:
            children: list = []
            self.play(SFX_ASTEROID_DESTROYED)
            # Monochrome wreckage: radius * 3 gray particles, 128-255.
            self.particles.extend(spawn_destruction_explosion(
                impact_point[0], impact_point[1], asteroid.radius))
        else:
            children = asteroid.split()
            self.play(SFX_ASTEROID_SPLIT)
            # Colorful debris: one random yellow/red/orange per particle.
            self.particles.extend(spawn_split_explosion(
                impact_point[0], impact_point[1], asteroid.radius))
        if random.random() < self.powerup_drop_chance():
            self.powerups.append(spawn_drop_powerup(asteroid.x, asteroid.y))
            self.play(SFX_POWERUP_SPAWN)
        if random.random() < FUEL_POD_DROP_CHANCE:
            # Independent of the powerup roll: a single event CAN release
            # both (spec: Fuel - its own 2% on every event). The spawn cue
            # covers pods too (sfx/README: "powerup icon or fuel pod").
            self.fuel_pods.append(spawn_fuel_pod(asteroid.x, asteroid.y))
            self.play(SFX_POWERUP_SPAWN)
        return children

    def powerup_drop_chance(self) -> float:
        # 8/6/4/2% on levels 1-4, then 1% forever (spec: Powerups).
        return POWERUP_DROP_CHANCES[
            min(self.level, len(POWERUP_DROP_CHANCES)) - 1]

    # -------------------------------------------------------------------- UFOs

    def damage_ufo(self, ufo, damage: int = UFO_DAMAGE_STANDARD) -> None:
        """Apply weapon damage to a saucer's armor (issue #3).

        The saucer answers for its own armor (entities/ufo.py); this is where
        the world decides whether that answer was a kill, because the
        explosion, the cue and the payout belong to the world, not to the
        victim. Every hostile hit in the game comes through here EXCEPT a
        gravity well's crush, which consumes the saucer outright.
        """
        if ufo.hit(damage):
            self.destroy_ufo(ufo)

    def destroy_ufo(self, ufo) -> None:
        """Remove a UFO from play regardless of the cause (a depleted armor
        bar, or a gravity well's core). The ValueError guard matters: several
        player weapons (or the shield) can target the same UFO in one frame -
        the destruction SFX, the 100-particle light red explosion and the
        payout each fire exactly once, on the removal that actually happens.
        """
        try:
            self.ufos.remove(ufo)
        except ValueError:
            return  # already shredded by another hit this frame
        # Counted AFTER the removal, so the same one-frame pile-on that the
        # ValueError guard absorbs cannot bank the kill twice (issue #9).
        self._ufo_kills += 1
        self.play(SFX_UFO_DESTROYED)
        self.particles.extend(spawn_ufo_explosion(ufo.x, ufo.y))
        self.spawn_ufo_rewards(ufo.x, ufo.y)

    def spawn_ufo_rewards(self, x: float, y: float) -> None:
        """A downed saucer pops UFO_DROP_COUNT_RANGE drops (issue #3), each
        slot independently a powerup icon or a fuel pod.

        These are a GUARANTEED payout, not one of the asteroid event's
        level-based chance rolls: a saucer that now takes up to eight hits has
        to pay for the trouble, and a player who finally kills one should find
        the field richer, not merely relieved.

        The drops go on a ring around the wreck (see UFO_DROP_SPREAD_RADIUS)
        rather than all on its center, and every one of them is born with the
        normal POWERUP_GRACE - which does NOT protect it from another saucer
        parked on the wreck, since the steal pass ignores grace by design.
        Parking a hostile on a fresh kill is therefore a real (and
        self-inflicted) way to lose the payout.
        """
        width, height = self.app.screen.get_size()
        count = random.randint(*UFO_DROP_COUNT_RANGE)
        # One random bearing for the whole burst, then evenly spaced: three
        # drops thrown at independent random angles could land on top of each
        # other, which is the stacking this ring exists to avoid.
        first_bearing = random.uniform(0.0, 2.0 * math.pi)
        for index in range(count):
            bearing = first_bearing + index * (2.0 * math.pi / count)
            drop_x, drop_y = wrap_around(
                x + math.cos(bearing) * UFO_DROP_SPREAD_RADIUS,
                y + math.sin(bearing) * UFO_DROP_SPREAD_RADIUS,
                0.0, width, height)
            if random.random() < UFO_DROP_POWERUP_CHANCE:
                self.powerups.append(spawn_drop_powerup(drop_x, drop_y))
            else:
                self.fuel_pods.append(spawn_fuel_pod(drop_x, drop_y))
            # sfx/README defines the spawn cue per appearance, and the
            # asteroid event plays it per drop - same rule here, so a triple
            # payout really does sound like one.
            self.play(SFX_POWERUP_SPAWN)

    # ---------------------------------------------------------------- missiles

    def destroy_missile(self, missile) -> None:
        """Remove a missile from play regardless of the cause (its own
        impact, the player's cannon/laser/shield/mine blast, an enemy bullet,
        or a gravity well's core).

        Deliberately silent: sfx/README.md has no "shot-down missile" cue, and
        inventing one would put a sample in the pack that its own README
        cannot explain. It does scatter light-gray wreckage (the same
        grayscale burst a small asteroid uses, scaled to the missile's 10 px
        bounding circle) so an interception is at least visible. The
        ValueError guard matters for the usual reason: several passes can
        reach the same missile in one frame, and the debris must appear once.
        """
        try:
            self.missiles.remove(missile)
        except ValueError:
            return  # already blown up this frame
        self.particles.extend(spawn_destruction_explosion(
            missile.x, missile.y, missile.radius))

    # ------------------------------------------------------------------- mines

    def detonate_mine(self, mine) -> list:
        """Detonate a mine: remove it from play, play the SFX, add the
        100-particle brown explosion. Returns the 8-way burst projectiles
        (the caller appends them to ``self.mine_projectiles``).

        The ValueError guard matters: several detonation paths (player
        projectile, laser, shield, contact, fuse) can all target the same
        mine in one frame - the SFX and explosion each fire exactly once.
        """
        try:
            self.mines.remove(mine)
        except ValueError:
            return []  # already detonated this frame
        self.play(SFX_MINE_DETONATE)
        self.particles.extend(spawn_mine_detonation(mine.x, mine.y))
        return self._mine_burst_projectiles(mine)

    def _mine_burst_projectiles(self, mine) -> list:
        """The 8-way burst: ``CannonProjectile`` instances seeded at the
        mine's position with velocity = mine velocity plus the burst speed
        along each of the 8 compass angles. The spec is the mine's OWN
        power level (fixed at launch), not the current weapon."""
        _cap, size, speed, color = MINE_LEVEL_SPECS[mine.power_level - 1]
        projectiles = []
        for angle_deg in MINE_BURST_ANGLES:
            rad = math.radians(angle_deg)
            projectiles.append(CannonProjectile(
                x=mine.x, y=mine.y,
                vx=mine.vx + speed * math.cos(rad),
                vy=mine.vy + speed * math.sin(rad),
                size=size, color=color,
                distance_limit=MINE_BURST_PROJECTILE_DISTANCE,
                grace_frames=0,  # no grace (spec: bursts fly at once)
            ))
        return projectiles

    # ------------------------------------------------------------------- drops

    def destroy_drop(self, drop) -> None:
        """Remove a powerup icon or fuel pod from play regardless of the
        cause (projectile, beam, shield, drifting rock, stolen by a UFO).
        The destruction cue (sfx/README: covers both kinds) plays once, on
        the removal that actually happens."""
        try:
            self.powerups.remove(drop)
            self.play(SFX_POWERUP_DESTROYED)
        except ValueError:
            pass  # not an icon - check the pod list below
        try:
            self.fuel_pods.remove(drop)
            self.play(SFX_POWERUP_DESTROYED)
        except ValueError:
            pass  # already consumed by another collision this frame
