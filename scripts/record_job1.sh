cd /downloads/aurum
export GROQ_API_KEY="$(cat /home/sandbox/.vault/groq-api-key-1-demo-595f31/password)" ONE_PROVIDER=groq ONE_RECORD=1 ONE_REPLAY=/tmp/cs.json ONE_MAX_STEPS=90 ONE_KEEP_MSGS=12 ONE_MAX_CTX_CHARS=9000
GOAL="Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk."
for i in $(seq 1 12); do
  for M in openai/gpt-oss-120b qwen/qwen3.8-27b; do
    rm -f /tmp/s.db*; ONE_GROQ_MODEL=$M ONE_DB=/tmp/s.db ONE_LOG=/tmp/s.db.jsonl python3 run_cli.py "$GOAL" --auto-approve > /tmp/s.log 2>&1
    if grep -q '^\[done\]' /tmp/s.log; then echo SUCCESS $M; cp /tmp/s.log /tmp/s_success.log; exit 0; fi
    echo "try $i $M: $(grep -o 'Please try again in [^.]*' /tmp/s.log | tail -1) $(grep -o 'steps=[0-9]*' /tmp/s.log | tail -1)"
  done
  sleep 60
done
