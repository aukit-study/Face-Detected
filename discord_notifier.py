import requests
import time
import os
import json
from datetime import datetime
try:
    import config
except ImportError:
    config = None

class DiscordNotifier:
    def __init__(self):
        self.webhook_url = getattr(config, 'DISCORD_WEBHOOK_URL', None)
        self.camera_name = getattr(config, 'CAMERA_NAME', "Webcam")

    def send_alert(self, image_path, face_image_path=None, object_id=None):
        if not self.webhook_url or self.webhook_url == "YOUR_WEBHOOK_URL_HERE":
            print("Discord Webhook URL not configured. Skipping alert.")
            return

        if not os.path.exists(image_path):
            print(f"Image not found: {image_path}")
            return

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # ID String
        id_str = f"ID: {object_id}" if object_id is not None else "ID: Unknown"

        # Prepare the payload
        payload = {
            "username": "Face Detection Bot",
            "avatar_url": "https://ih1.redbubble.net/image.1002213549.0632/st,small,507x507-pad,600x600,f8f8f8.jpg",
            "embeds": [
                {
                    "title": f"🚨 Face Detected! ({id_str})",
                    "color": 16711680, # Red
                    "fields": [
                        {
                            "name": "🆔 Identity",
                            "value": f"**{id_str}**",
                            "inline": True
                        },
                        {
                            "name": "📍 Camera Location",
                            "value": self.camera_name,
                            "inline": True
                        },
                        {
                            "name": "⏰ Time",
                            "value": timestamp,
                            "inline": False
                        },
                         {
                            "name": "🆔 Image ID",
                            "value": os.path.basename(image_path),
                            "inline": False
                        }
                    ],
                    "footer": {
                        "text": "Face Detection System"
                    },
                    "timestamp": datetime.utcnow().isoformat()
                }
            ]
        }

        # Prepare the file
        try:
            files = {}
            # Full Scene
            files["file1"] = (os.path.basename(image_path), open(image_path, "rb"), "image/jpeg")
            
            # Face Crop (if available)
            if face_image_path and os.path.exists(face_image_path):
                 files["file2"] = (os.path.basename(face_image_path), open(face_image_path, "rb"), "image/jpeg")

            # Discord requires payload_json for complex requests with files
            data = {
                "payload_json": json.dumps(payload)
            }
            
            response = requests.post(self.webhook_url, data=data, files=files)
            
            # Close files
            for k, v in files.items():
                v[1].close()
            
            if response.status_code == 204 or response.status_code == 200:
                print("✅ Discord alert sent successfully.")
            else:
                print(f"❌ Failed to send Discord alert. Status: {response.status_code}, Response: {response.text}")
        except Exception as e:
            print(f"❌ Error sending Discord alert: {e}")

if __name__ == "__main__":
    # Test
    print("Testing Discord Webhook...")
    notifier = DiscordNotifier()
    # Create a dummy file for testing if needed, or just warn
    print("To test, call notifier.send_alert('path/to/image.jpg')")
