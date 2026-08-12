// done-sound.js — play a gentle chime when the agent finishes a turn.
//
// Listens for the `session.idle` event (agent finished, waiting for input)
// and plays a soft two-note chime so the user knows to come back. The chime
// asset lives at scripts/assets/done-chime.wav and is played via the first
// available player (pw-play, paplay, aplay, mpv). Silent when no player
// exists. Never throws.
//
// Auto-discovered by opencode from .opencode/plugins/ (no config entry).

export const DoneSound = async ({ directory }) => {
  const { join } = await import("node:path");
  const chimePath = join(directory, "scripts", "assets", "done-chime.wav");

  const play = () => {
    try {
      const players = [
        ["pw-play", chimePath],
        ["paplay", chimePath],
        ["aplay", "-q", chimePath],
        ["mpv", "--really-quiet", chimePath],
      ];
      for (const [cmd, ...args] of players) {
        const bin = Bun.which(cmd);
        if (bin) {
          Bun.spawn([bin, ...args], { stdout: "ignore", stderr: "ignore" });
          return;
        }
      }
    } catch {}
  };

  let startTs = Date.now();
  let lastPlayed = 0;

  return {
    event: async ({ event }) => {
      if (event.type !== "session.idle") return;
      const now = Date.now();
      // Skip the initial idle at startup and duplicate idle bursts.
      if (now - startTs < 4000) return;
      if (now - lastPlayed < 2000) return;
      lastPlayed = now;
      play();
    },
  };
};
