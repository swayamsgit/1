"""Generate narration WAVs with Gemini TTS (free tier)."""
import base64, json, os, sys, wave, requests
key = open(os.environ["GEMINI_API_KEY_FILE"]).read().strip()
TEXT = {
"intro": "This is 1. A general-purpose construction job agent, built for the Kaya AI Grand Challenge, Track one, Amber Computer. Give it a job in plain English. It does the job, asks before anything it can't undo, and shows its work.",
"A": "Here is a real job. Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk. 1 has no script for this. It plans the steps itself. It lists the late submittals, ranks schedule risk with date math done in code, looks up each vendor, and drafts a chase email for each one. Sending is irreversible, so it stops. Seven emails are waiting for a human. Nothing has gone out.",
"B": "I read the first draft and approve it, then approve the rest. Only now do the emails go out. Project time passes, vendors reply, and 1 reads each reply before it touches the log. In this recording the process was killed mid job. 1 resumed from its saved state and did not send anything twice.",
"D": "Here is the report. Every finding cites the exact rows and messages it came from, with a confidence score. Switchgear, transformers and UPS are at risk, with float in days computed by code, not guessed. One vendor's reply contradicts our records, so 1 flags it for a human instead of believing it.",
"C": "A different job, with no rebuilding. Level three switchgear bids, and check supplier datasheets against the spec. The compliance specialist quotes both documents word for word, and any quote it can't verify is dropped. It caught a generator fuel tank sized for thirty six hours against a forty eight hour spec, and a UPS battery at eight minutes against ten. Open questions go to a human.",
"outro": "1 runs as an M C P server, so Amber can call it. Every irreversible action is gated, every step is logged, and nothing is made up. It runs on the free tier, at zero dollars per run. The code and README are in the repo.",
}
for k, t in TEXT.items():
    body = {"contents": [{"parts": [{"text": "Say in a calm, confident, clear voice at a steady pace: " + t}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Charon"}}}}}
    for attempt in range(4):
        r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
                          headers={"x-goog-api-key": key}, json=body, timeout=90)
        if r.status_code == 200: break
    r.raise_for_status()
    pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    with wave.open(f"{k}.wav", "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    print(k, len(pcm) / 48000, "s")
