"""Mixer format for loading the bundled .wav effects."""

# Mixer pre_init configuration, applied before pygame.init() so the mixer
# setup is visible in one place. The values match both the shipped WAV
# format (44.1 kHz, 16-bit) and pygame's own defaults, so this is
# documentation of the config rather than a workaround.
SFX_SAMPLE_RATE = 44100
SFX_SAMPLE_SIZE = -16                          # signed 16-bit
SFX_MIXER_CHANNELS = 2    # stereo (1=mono); NOT the number of simultaneous voices
SFX_MIXER_BUFFER = 512
