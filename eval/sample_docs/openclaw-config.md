# OpenClaw Configuration

OpenClaw reads one JSON configuration file that lists the channels, the model provider and the agent settings. Edit the file with care, because a stray curly quote can break the whole thing. Writing the file with a heredoc avoids that problem.

Environment variables such as tokens belong in a separate service override, not in the shared config. After any change, restart the service and read the log to confirm it started cleanly.

The agent has its own workspace folder where notes and project files live. Keep personal documents out of any folder that is pushed to a public repository.
