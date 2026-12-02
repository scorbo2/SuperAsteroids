"""Cosmetic systems: explosion/exhaust particles and the twinkling starfield.

Spec: SuperAsteroids2.md -> "Particle effects" and "Starfield background". These
two systems have no collision role at all, so the tests care about three things:
the spec's particle COUNTS, the self-removing fade contract that lets the game
state advance the whole field with one list comprehension, and the fact that a
particle never leaves a trace on the field when it dies.
"""

import math

import pytest

from superasteroids.constants import (
    GRAVITY_WELL_COLLAPSE_PARTICLE_COUNT,
    GRAVITY_WELL_INFALL_PARTICLES,
    LIGHT_RED,
    MINE_DETONATION_COLOR,
    MINE_DETONATION_PARTICLE_COUNT,
    PARTICLE_ALPHA_DECAY_RANGE,
    PARTICLE_COUNT_PER_RADIUS,
    PARTICLE_SPEED_RANGE,
    SPLIT_PARTICLE_COLORS,
    STAR_BRIGHTNESS_RATE,
    STAR_COUNT_RANGE,
    STAR_MAX_BRIGHTNESS,
    THRUSTER_ALPHA_DECAY_RANGE,
    THRUSTER_BACK_SPEED_RANGE,
    THRUSTER_COLORS,
    THRUSTER_PUFFS_PER_FRAME_RANGE,
    THRUSTER_PUFF_RADIUS_RANGE,
    UFO_PARTICLE_COUNT,
    WRECKAGE_BRIGHTNESS_RANGE,
)
from superasteroids.effects import particles as particles_module
from superasteroids.effects.particles import (
    ExplosionParticle,
    ThrusterPuff,
    spawn_destruction_explosion,
    spawn_gravity_well_collapse,
    spawn_gravity_well_infall,
    spawn_mine_detonation,
    spawn_split_explosion,
    spawn_thruster_puffs,
    spawn_ufo_explosion,
)
from superasteroids.effects import starfield as starfield_module
from superasteroids.effects.starfield import Starfield

WIDTH, HEIGHT = 800, 600


# ---------------------------------------------------------------- particles

class TestParticleLifetime:
    def test_a_particle_should_fade_and_then_report_its_own_death(self):
        # GIVEN a particle with a 50% per-frame decay, THEN update() returns True
        # while it is still visible and False on the frame it fades out. That
        # return value is the whole cleanup contract: the game state advances the
        # entire field with one list filter and never tracks ages:
        particle = ExplosionParticle(x=0.0, y=0.0, vx=0.0, vy=0.0,
                                     color=LIGHT_RED, decay_fraction=0.5)
        alive = [particle.update() for _ in range(10)]
        # 255 halves each frame, so it is still >= 1.0 through frame 7 and drops
        # below it on frame 8:
        assert alive[:7] == [True] * 7
        assert alive[7] is False
        assert alive[8:] == [False] * 2

    def test_a_particle_should_drift_without_wrapping(self):
        # GIVEN a particle heading off the right edge, THEN its x keeps growing
        # past the screen. Particles are pure decoration and the state never
        # wraps them, which is why a big explosion does not reappear on the other
        # side of the field (spec: particles are not objects):
        particle = ExplosionParticle(x=795.0, y=300.0, vx=10.0, vy=0.0,
                                     color=LIGHT_RED, decay_fraction=0.01)
        particle.update()
        assert particle.x == 805.0

    def test_a_slower_decay_should_outlive_a_faster_one(self):
        # GIVEN two particles at the same place, one decaying at the range's
        # floor and one at its ceiling, THEN the slow one is visible long after
        # the fast one is gone. The per-particle random decay is what stops an
        # explosion from blinking out all at once:
        slow = ExplosionParticle(0.0, 0.0, 0.0, 0.0, LIGHT_RED,
                                 PARTICLE_ALPHA_DECAY_RANGE[0])
        fast = ExplosionParticle(0.0, 0.0, 0.0, 0.0, LIGHT_RED,
                                 PARTICLE_ALPHA_DECAY_RANGE[1])
        slow_life = 0
        while slow.update():
            slow_life += 1
        fast_life = 0
        while fast.update():
            fast_life += 1
        assert slow_life > fast_life


class TestExplosionFactories:
    def test_a_split_should_throw_three_particles_per_pixel_of_radius(
            self, stub_random):
        # GIVEN the split-debris factory, THEN the count is radius x 3 (the
        # spec's 40 px rock -> 120 particles) and every particle is one of the
        # three bright colours, because a split is meant to look colourful:
        stub_random(particles_module, seed="split")
        for radius in (40.0, 26.67, 17.78):
            burst = spawn_split_explosion(10.0, 20.0, radius)
            assert len(burst) == int(radius * PARTICLE_COUNT_PER_RADIUS)
            assert all(p.color in SPLIT_PARTICLE_COLORS for p in burst)
        assert PARTICLE_COUNT_PER_RADIUS == 3

    def test_a_destruction_should_throw_the_same_count_in_grayscale(self,
                                                                  stub_random):
        # GIVEN the destruction-debris factory (a rock too small to split, or a
        # level-3 laser), THEN the count is the same radius x 3 but every colour
        # is monochrome in the spec's 128-255 range. The split/destroy pair is
        # the game's only visual "did it break again or is it gone" tell:
        stub_random(particles_module, seed="destroy")
        burst = spawn_destruction_explosion(0.0, 0.0, 40.0)
        assert len(burst) == 120
        for particle in burst:
            red, green, blue = particle.color
            assert red == green == blue
            assert WRECKAGE_BRIGHTNESS_RANGE[0] <= red <= (
                WRECKAGE_BRIGHTNESS_RANGE[1])

    def test_a_saucer_should_always_burst_into_a_hundred_light_red(self,
                                                                 stub_random):
        # GIVEN the saucer explosion, THEN it is a flat 100 light-red particles
        # on every call (spec: Enemy UFOs). Flat, not radius-scaled: saucers have
        # no size levels:
        stub_random(particles_module, seed="ufo")
        burst = spawn_ufo_explosion(5.0, 5.0)
        assert len(burst) == UFO_PARTICLE_COUNT == 100
        assert all(p.color == LIGHT_RED for p in burst)

    def test_a_mine_detonation_should_burst_a_hundred_brown(self, stub_random):
        # GIVEN the mine detonation, THEN it is a flat 100 brown particles - the
        # same count as a saucer, which the constants note is deliberate (spec:
        # "same as the UFO explosion"):
        stub_random(particles_module, seed="mine")
        burst = spawn_mine_detonation(5.0, 5.0)
        assert len(burst) == MINE_DETONATION_PARTICLE_COUNT == 100
        assert all(p.color == MINE_DETONATION_COLOR for p in burst)

    @pytest.mark.parametrize("factory", [spawn_split_explosion,
                                         spawn_destruction_explosion,
                                         spawn_ufo_explosion,
                                         spawn_mine_detonation])
    def test_every_explosion_should_start_at_the_impact_and_fly_outward(
            self, stub_random, factory):
        # GIVEN any explosion at a known point, THEN the particles all start
        # there with a speed inside the spec's 5-15 px/frame band and headings
        # that actually fan around the circle. A factory that forgot the origin
        # would decorate the last explosion's position instead of this one:
        stub_random(particles_module, seed="origin")
        burst = factory(123.0, 45.0, 40.0) if factory in (
            spawn_split_explosion, spawn_destruction_explosion) else factory(
            123.0, 45.0)
        assert all((p.x, p.y) == (123.0, 45.0) for p in burst)
        speeds = [math.hypot(p.vx, p.vy) for p in burst]
        assert all(PARTICLE_SPEED_RANGE[0] - 1e-9 <= s <= (
            PARTICLE_SPEED_RANGE[1] + 1e-9) for s in speeds)
        assert len({round(math.atan2(p.vy, p.vx), 2) for p in burst}) > 20


class TestGravityWellEffects:
    def test_the_infall_puff_should_fall_straight_inward(self, stub_random):
        # GIVEN one ambient puff, THEN the specks start on the field's rim and
        # travel toward the core. The field itself is invisible by design, so
        # this inward drift is the only thing that tells the player a pull is
        # happening at all:
        from superasteroids.entities.gravity_well import GravityWell
        stub_random(particles_module, seed="infall")
        well = GravityWell(x=400.0, y=300.0, power_level=1)
        puff = spawn_gravity_well_infall(well)
        assert len(puff) == GRAVITY_WELL_INFALL_PARTICLES
        for particle in puff:
            start_radius = math.hypot(particle.x - well.x,
                                      particle.y - well.y)
            assert start_radius == pytest.approx(well.pull_radius, rel=1e-6)
            # Heading inward means the next step is closer to the core:
            ahead = math.hypot(particle.x + particle.vx - well.x,
                               particle.y + particle.vy - well.y)
            assert ahead < start_radius

    def test_a_collapse_should_burst_outward_in_the_wells_own_colour(
            self, stub_random):
        # GIVEN the collapse effect, THEN a fixed 40 particles leave the core in
        # the well's colour at the collapse speed range. The count does NOT scale
        # with power level (the field size already sells the difference), and the
        # outward direction is the "the field let go" signal:
        from superasteroids.entities.gravity_well import GravityWell
        stub_random(particles_module, seed="collapse")
        well = GravityWell(x=400.0, y=300.0, power_level=3)
        burst = spawn_gravity_well_collapse(well)
        assert len(burst) == GRAVITY_WELL_COLLAPSE_PARTICLE_COUNT
        assert all(p.color == well.color for p in burst)
        for particle in burst:
            assert (particle.x, particle.y) == (well.x, well.y)
            ahead = math.hypot(particle.x + particle.vx - well.x,
                               particle.y + particle.vy - well.y)
            assert ahead > 0.0

    def test_a_level_five_well_should_burst_in_orange(self, stub_random):
        # GIVEN the top-level well, THEN its debris carries the level-5 colour,
        # so the collapse of a big well is readable across the screen:
        from superasteroids.entities.gravity_well import GravityWell
        stub_random(particles_module, seed="collapse5")
        well = GravityWell(x=10.0, y=10.0, power_level=5)
        assert all(p.color == (255, 165, 0)
                   for p in spawn_gravity_well_collapse(well))


class TestThrusterExhaust:
    def test_a_thrusting_frame_should_eject_two_or_three_puffs(self,
                                                             stub_random):
        # GIVEN the ship thrusting, THEN one frame emits 2-3 exhaust circles and
        # both ends of the range occur. The count is random per frame, which is
        # what stops the plume looking like a strobe:
        stub_random(particles_module, seed="puffs")
        launcher = _craft(angle=270.0)
        counts = set()
        for _ in range(40):
            counts.add(len(spawn_thruster_puffs(launcher)))
        assert counts <= set(range(THRUSTER_PUFFS_PER_FRAME_RANGE[0],
                                   THRUSTER_PUFFS_PER_FRAME_RANGE[1] + 1))
        assert counts == {2, 3}

    def test_the_exhaust_should_come_from_the_tail_not_the_cockpit(
            self, stub_random):
        # GIVEN a ship pointing up-screen, THEN every puff starts half a hull
        # BELOW the centre (the thrusters' position from the craft's own drawing
        # code) and is kicked backward, i.e. down-screen, on top of the ship's
        # own velocity:
        stub_random(particles_module, seed="tail")
        launcher = _craft(x=400.0, y=300.0, vx=0.0, vy=-5.0, angle=270.0)
        puffs = spawn_thruster_puffs(launcher)
        for puff in puffs:
            assert puff.y > launcher.y, "puffs belong behind the ship"
            # The kick is BACKWARD along the heading (down-screen, +y, for a
            # nose-up ship) on top of the ship's own -5 px/frame drift:
            assert THRUSTER_BACK_SPEED_RANGE[0] - 5.0 - 1e-9 <= puff.vy <= (
                THRUSTER_BACK_SPEED_RANGE[1] - 5.0 + 1e-9)
            assert puff.vx == pytest.approx(0.0, abs=1e-9), (
                "the spec gives the exhaust no lateral spread")

    def test_the_exhaust_radius_colour_and_decay_should_all_be_random(
            self, stub_random):
        # GIVEN a plume, THEN each puff carries its own radius in the spec's 3-8
        # px band, one of the three exhaust colours, and a slower decay than
        # debris (an exhaust trail that vanished as fast as debris would read as
        # dots, not a plume):
        stub_random(particles_module, seed="look")
        launcher = _craft()
        puffs = [puff for _ in range(40)
                 for puff in spawn_thruster_puffs(launcher)]
        assert all(isinstance(puff, ThrusterPuff) for puff in puffs)
        assert all(THRUSTER_PUFF_RADIUS_RANGE[0] <= puff.radius <= (
            THRUSTER_PUFF_RADIUS_RANGE[1]) for puff in puffs)
        assert {puff.color for puff in puffs} <= set(THRUSTER_COLORS)
        assert all(THRUSTER_ALPHA_DECAY_RANGE[0] <= puff.decay_fraction <= (
            THRUSTER_ALPHA_DECAY_RANGE[1]) for puff in puffs)
        assert THRUSTER_ALPHA_DECAY_RANGE[1] < PARTICLE_ALPHA_DECAY_RANGE[1]

    def test_a_missile_should_vent_from_its_own_tail(self, stub_random,
                                                    real_missile):
        # GIVEN the same factory handed a homing rocket and half its length, THEN
        # the puffs appear behind the rocket rather than at its nose. The spec
        # asks for "the same visual effects as the player's ship", and one shared
        # factory with a tail offset is how "the same" stays true:
        stub_random(particles_module, seed="missile-exhaust")
        missile = real_missile(400.0, 300.0, angle=270.0)
        puffs = spawn_thruster_puffs(missile, missile.rear_offset)
        assert puffs
        assert all(puff.y > missile.y for puff in puffs)


def _craft(x=400.0, y=300.0, vx=0.0, vy=0.0, angle=0.0):
    from superasteroids.entities.player import PlayerCraft
    craft = PlayerCraft(x=x, y=y)
    craft.vx, craft.vy, craft.angle = vx, vy, angle
    return craft


# --------------------------------------------------------------- the starfield

class TestStarfield:
    def test_a_field_should_scatter_150_to_300_single_pixels(self,
                                                           stub_random):
        # GIVEN a new field for this window, THEN the star count is inside the
        # spec's 150-300 range and every star is inside the window (a star placed
        # off-screen would be a permanently missing twinkle):
        stub_random(starfield_module, seed="field")
        field = Starfield(WIDTH, HEIGHT)
        assert STAR_COUNT_RANGE[0] <= len(field._stars) <= (
            STAR_COUNT_RANGE[1])
        for star in field._stars:
            assert 0.0 <= star.x < WIDTH
            assert 0.0 <= star.y < HEIGHT

    def test_the_stars_should_start_at_random_phases(self, stub_random):
        # GIVEN a new field, THEN the brightnesses are spread over the cycle
        # rather than all at zero. A field that starts in lockstep would pulse as
        # one flat sheet, which is exactly the effect the spec's "subtle" rules
        # out:
        stub_random(starfield_module, seed="phase")
        field = Starfield(WIDTH, HEIGHT)
        assert len({round(s.brightness, 3) for s in field._stars}) > 50
        assert {s.rising for s in field._stars} == {True, False}

    def test_a_star_should_breathe_between_black_and_the_maximum(self,
                                                               stub_random):
        # GIVEN one star, THEN over a full cycle its brightness touches both ends
        # of the 0-192 range and reverses at each, never overshooting. The step is
        # 0.1% of the maximum per frame, which is why it takes ~32 s for a star to
        # go dark to bright:
        stub_random(starfield_module, seed="breathe")
        field = Starfield(WIDTH, HEIGHT)
        star = field._stars[0]
        seen = set()
        for _ in range(4500):
            field.update()
            seen.add(round(star.brightness, 6))
            assert 0.0 <= star.brightness <= STAR_MAX_BRIGHTNESS
        assert 0.0 in seen and float(STAR_MAX_BRIGHTNESS) in seen

    def test_the_step_should_be_a_thousandth_of_the_range_per_frame(self,
                                                                  stub_random):
        # GIVEN a star rising, THEN one frame adds 0.1% of the maximum brightness
        # (0.192 of 192). Pinning the magnitude because the same constant named
        # "rate" could plausibly be read as a fraction of the current value:
        stub_random(starfield_module, seed="step")
        field = Starfield(WIDTH, HEIGHT)
        star = field._stars[0]
        star.brightness = 100.0
        star.rising = True
        field.update()
        assert star.brightness == pytest.approx(
            100.0 + STAR_MAX_BRIGHTNESS * STAR_BRIGHTNESS_RATE)

    def test_drawing_should_paint_grayscale_pixels_only(self, stub_random,
                                                       surface):
        # GIVEN a small field drawn on a black screen, THEN every painted pixel is
        # grayscale (all three components equal) and the paint is exactly one
        # pixel per star. The starfield is the only thing visible behind the menu
        # and the game, so a coloured or 2x2 star would be obvious:
        stub_random(starfield_module, seed="draw")
        field = Starfield(200, 200)
        field.draw(surface)
        painted = {(x, y) for x in range(200) for y in range(200)
                   if surface.get_at((x, y))[:3] != (0, 0, 0)}
        # A star whose brightness rounds to zero paints black, so the painted set
        # is the set of bright-enough stars (two stars may also share a pixel):
        assert painted == {(int(star.x), int(star.y))
                           for star in field._stars
                           if round(star.brightness) > 0}
        for x, y in painted:
            red, green, blue = surface.get_at((x, y))[:3]
            assert red == green == blue

    def test_a_bright_star_should_be_visible_and_a_dark_one_not(self,
                                                               stub_random,
                                                               surface):
        # GIVEN two stars, one at each end of the brightness cycle, THEN the bright
        # one paints and the dark one paints black. A star that never reached zero
        # would leave 300 permanent dots and the sky would never rest:
        stub_random(starfield_module, seed="two")
        field = Starfield(200, 200)
        field._stars = []
        from superasteroids.effects import starfield as module
        bright = module._Star(200, 200)
        bright.x, bright.y, bright.brightness = 10.0, 10.0, STAR_MAX_BRIGHTNESS
        dark = module._Star(200, 200)
        dark.x, dark.y, dark.brightness = 20.0, 20.0, 0.0
        field._stars = [bright, dark]
        field.draw(surface)
        assert surface.get_at((10, 10))[:3] != (0, 0, 0)
        assert surface.get_at((20, 20))[:3] == (0, 0, 0)
