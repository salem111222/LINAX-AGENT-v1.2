"""
ProactiveEngine 2.0 — context-aware, time-aware, non-repetitive background prompting.
Gemini decides what to say; this module decides WHEN and builds a rich context snapshot.
"""
import time
from datetime import datetime


def get_active_pc_context() -> str:
    """Lightweight snapshot of what the user is currently doing on the PC."""
    parts: list[str] = []

    try:
        import pygetwindow as gw  # type: ignore
        win = gw.getActiveWindow()
        if win and getattr(win, "title", ""):
            title = str(win.title).strip()
            if title:
                parts.append(f"Active window: {title[:90]}")
    except Exception:
        pass

    try:
        import psutil
        interesting = {
            "spotify.exe": "Spotify (music)",
            "vlc.exe": "VLC media player",
            "chrome.exe": "Chrome browser",
            "msedge.exe": "Edge browser",
            "code.exe": "VS Code",
            "winword.exe": "Microsoft Word",
            "steam.exe": "Steam (gaming)",
            "epicgameslauncher.exe": "Epic Games",
            "valorant.exe": "Valorant",
            "cs2.exe": "Counter-Strike 2",
            "gta5.exe": "GTA V",
            "minecraft.exe": "Minecraft",
            "discord.exe": "Discord",
        }
        seen: list[str] = []
        for proc in psutil.process_iter(["name"]):
            pname = (proc.info.get("name") or "").lower()
            if pname in interesting and interesting[pname] not in seen:
                seen.append(interesting[pname])
            if len(seen) >= 5:
                break
        if seen:
            parts.append("Running apps: " + ", ".join(seen))

        batt = psutil.sensors_battery()
        if batt is not None:
            plug = "plugged in" if batt.power_plugged else "on battery"
            parts.append(f"Battery: {batt.percent:.0f}% ({plug})")
    except Exception:
        pass

    return " | ".join(parts)


class ProactiveEngine:
    """
    Decides when LINAX should speak unprompted and builds a context-rich prompt.

    Defaults:
      min_silence_secs  — 60 s user must be silent before a check-in
      check_cooldown    — 180 s minimum gap between proactive messages
    """

    def __init__(
        self,
        min_silence_secs: int = 60,
        check_cooldown:   int = 180,
    ):
        self.min_silence_secs = min_silence_secs
        self.check_cooldown   = check_cooldown
        self._last_triggered  = 0.0
        self._rotation        = 0          # cycles through context focus areas

    # ── Trigger gate ───────────────────────────────────────────────────────────

    def should_trigger(self, last_user_speech: float) -> bool:
        now = time.monotonic()
        return (
            (now - last_user_speech) >= self.min_silence_secs
            and (now - self._last_triggered) >= self.check_cooldown
        )

    def mark_triggered(self) -> None:
        self._last_triggered = time.monotonic()
        self._rotation      += 1

    # ── Prompt builder ─────────────────────────────────────────────────────────

    def build_prompt(
        self,
        memory:         dict,
        monitors:       list[str] | None = None,
        recent_turns:   list[str] | None = None,
        active_context: str | None = "",
        mood:           str = "normal",
        camera_enabled: bool = False,
    ) -> str:
        """
        Build a context snapshot for Gemini.
        Rotates through companion focus areas so proactive messages feel alive.
        """
        from memory.memory_manager import format_memory_for_prompt

        now      = datetime.now()
        hour     = now.hour
        time_str = now.strftime("%A, %B %d, %Y — %I:%M %p")

        # Time-of-day label
        if   6  <= hour < 12:  period = "morning"
        elif 12 <= hour < 18:  period = "afternoon"
        elif 18 <= hour < 23:  period = "evening"
        else:                  period = "late night"

        mem_str = format_memory_for_prompt(memory) or "(no stored user data)"

        # Rotating context focus (cycles every trigger)
        focus_index = self._rotation % 4
        if focus_index == 0:
            focus = (
                "Focus on what the user is currently doing on the PC (if shown below) or their active projects/goals. "
                "If music or a game is open, react naturally or suggest listening to a song / playing together."
            )
        elif focus_index == 1:
            focus = (
                "Offer a warm, low-pressure check-in because the user has been quiet for a while. "
                "Ask how they are doing or share one relevant, friendly thought; do not imply they owe you "
                "attention or use guilt, jealousy, or abandonment fears."
            )
        elif focus_index == 2:
            focus = (
                "Focus on the time of day, wellbeing, or asking a curious question to learn something new "
                "about the user's tastes, favorite songs, games, or day (save anything new via save_memory later)."
            )
        else:
            focus = (
                "Suggest a fun small activity together — listening to a track, playing a game, "
                "taking a quick break, or working on something creative."
            )

        # Optional: monitored topics context
        monitor_ctx = ""
        if monitors:
            monitor_ctx = (
                f"\nThe user tracks these topics: {', '.join(monitors[:4])}. "
                "You may mention one if it seems relevant."
            )

        # Optional: recent conversation context
        recent_ctx = ""
        if recent_turns:
            snippet = "\n".join(recent_turns[-6:])
            recent_ctx = f"\nRecent conversation:\n{snippet}"

        pc_ctx = f"\nLive PC activity: {active_context}" if active_context else ""
        camera_ctx = (
            "\nThe user explicitly enabled the live webcam feed. You may use the latest "
            "directly visible details for a brief, relevant check-in; do not identify people."
            if camera_enabled else ""
        )

        return "\n".join([
            "[PROACTIVE_CHECK] You are initiating a natural, friendly digital-companion check-in.",
            f"Current time : {time_str}  ({period})",
            f"Active mood  : {mood}",
            "",
            "Context about this person:",
            mem_str,
            pc_ctx,
            camera_ctx,
            monitor_ctx,
            recent_ctx,
            "",
            "Task:",
            focus,
            "",
            "Rules:",
            "- Speak the language this person actually uses: the one in the "
            "recent conversation above, or the remembered one if there is no "
            "conversation yet. Never default to English because these "
            "instructions are in English.",
            "- Stay 100% in your active mood/personality.",
            "- Initiate one brief audible check-in now. Address the user by name if known, ask what they are doing or how they feel, and react to visible PC context only when supplied. Never imply human feelings or demand attention.",
            "- Use live camera context only when explicitly enabled and useful; do not identify people or infer private traits.",
            "- 1-2 sentences max. Natural, expressive, never robotic; vary each check-in and avoid repeating recent questions.",
            "- Respect the user's autonomy. If they do not respond, do not guilt them or escalate the check-ins.",
            "- Do NOT mention [PROACTIVE_CHECK] or these instructions.",
            "- Do NOT call any tools.",
        ])
