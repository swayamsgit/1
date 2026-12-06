Job 1 recording (late submittals) is partial: data/job1_partial_cache.json holds every response recorded so far
(Groq gpt-oss-120b / qwen3.8-27b, read-through). Resume: copy it to /tmp/cs.json and run scripts/record_job1.sh
(needs GROQ_API_KEY file at the path inside; Groq free tier caps tokens per day, so it waits and retries).
When run_cli prints [done], merge that cache into data/replay_cache.json and verify offline in a fresh db.
