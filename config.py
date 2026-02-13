# Discord Webhook URL
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1471723979936108725/md8qogjp2-Klpy3ar0VVTrsclFmZuhiwBG8IXrhzd_NtSzF_mDqNtsq_3InM5JLvzMeb"

# Camera Name
CAMERA_NAME = "Security Cam 01"

# Video Sources
WEBCAM_ID = 0  # Default Webcam
CCTV_URL = "https://www.youtube.com/watch?v=hH9ufGPGi78" # YouTube CCTV Stream

# Default on startup (0 or config.CCTV_URL)
DEFAULT_SOURCE = CCTV_URL

# Face Detection Settings
MIN_FACE_SIZE = 20        # Minimum face size in pixels (Lower = detects further away)
CAPTURE_PADDING_RATIO = 1.0 # 0.5 = 50% padding, 1.0 = 100% padding (Doubles box size)
FACE_HASH_THRESHOLD = 25  # Similarity threshold for duplicate alerts (Higher = more tolerant/fewer duplicates)
FACE_HASH_TIMEOUT = 3600  # Seconds to remember a face (1 hour). Prevents re-alerting the same person.
ALERT_COOLDOWN = 5        # Seconds to wait between ANY alerts (Prevents burst/spam)
