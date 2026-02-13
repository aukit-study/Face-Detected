import cv2
import threading
import time
import numpy as np

import os
import json
from datetime import datetime
import config

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

class VideoCamera:
    def __init__(self, source=None):
        # Use config source if not provided
        self.source = source if source is not None else config.DEFAULT_SOURCE
        
        self.is_youtube = False
        self._check_youtube()

        self.video = self._open_video()
        
        # 1. IMPROVEMENT: Try to set 1080p
        if not self.is_youtube:
            self.video.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
            self.video.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

        self.lock = threading.Lock()
        self.frame = None
        self.running = True
        self.face_count = 0
        self.status = "Offline"
        self.start_time = time.time()
        
        # Face Capture Config
        self.last_capture_time = 0
        self.capture_cooldown = 2  # Seconds
        self.capture_dir = "captured_faces"
        if not os.path.exists(self.capture_dir):
            os.makedirs(self.capture_dir)

        # Discord Notifier
        try:
            from discord_notifier import DiscordNotifier
            self.notifier = DiscordNotifier()
        except ImportError:
            print("Could not import DiscordNotifier. Alerts disabled.")
            self.notifier = None

        # Face Tracker
        from centroidtracker import CentroidTracker
        # increased maxDistance for 1080p resolution
        self.tracker = CentroidTracker(maxDisappeared=80, maxDistance=200)
        self.captured_ids = set()
        self.sent_face_hashes = [] # List of {hash, time} 
        self.last_global_alert_time = 0 # FOR ALERT COOLDOWN 
        self.load_hashes() # Load from file
        
        # 4. IMPROVEMENT: Persistence Counter
        self.id_persistence = {}

        # Haar Cascade (Fallback)
        self.face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

        # OpenCV YuNet Face Detection (DNN)
        self.yunet_model_path = "face_detection_yunet_2023mar.onnx"
        self.detector = None
        if os.path.exists(self.yunet_model_path):
            try:
                self.detector = cv2.FaceDetectorYN.create(
                    model=self.yunet_model_path,
                    config="",
                    input_size=(320, 320),
                    score_threshold=0.85,
                    nms_threshold=0.3,
                    top_k=5000,
                    backend_id=cv2.dnn.DNN_BACKEND_OPENCV,
                    target_id=cv2.dnn.DNN_TARGET_CPU
                )
                print("YuNet Face Detector Loaded.")
            except Exception as e:
                print(f"Failed to load YuNet: {e}")
        else:
            print("YuNet model not found. Using Haar Cascade fallback.")

        # Threading for frame capture
        self.thread = threading.Thread(target=self.update, args=())
        self.thread.daemon = True
        self.thread.start()

    def _check_youtube(self):
        self.is_youtube = False
        if isinstance(self.source, str) and ("youtube.com" in self.source or "youtu.be" in self.source):
            self.is_youtube = True
            if yt_dlp is None:
                print("Error: yt-dlp not found. Cannot play YouTube video.")
                self.source = 0 # Fallback
                self.is_youtube = False

    def set_source(self, new_source):
        """Switches the video source safely"""
        print(f"Switching source to: {new_source}")
        self.source = new_source
        self._check_youtube()
        
        # Release old video
        if self.video.isOpened():
            self.video.release()
        
        # Reset Persistence
        self.id_persistence = {}
            
        # Open new video
        self.video = self._open_video()

    def load_hashes(self):
        try:
            if os.path.exists("face_cache.json"):
                with open("face_cache.json", "r") as f:
                    self.sent_face_hashes = json.load(f)
                # Filter old hashes immediately
                current_time = time.time()
                self.sent_face_hashes = [h for h in self.sent_face_hashes if current_time - h['time'] < config.FACE_HASH_TIMEOUT]
                print(f"Loaded {len(self.sent_face_hashes)} face hashes from cache.")
        except Exception as e:
            print(f"Error loading hash cache: {e}")
            self.sent_face_hashes = []

    def save_hashes(self):
        try:
            with open("face_cache.json", "w") as f:
                json.dump(self.sent_face_hashes, f)
        except Exception as e:
            print(f"Error saving hash cache: {e}")

    def _open_video(self):
        if self.is_youtube:
            try:
                print(f"Extracting YouTube stream from: {self.source}")
                ydl_opts = {'format': 'best[ext=mp4]/best'}
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(self.source, download=False)
                    url = info['url']
                    cap = cv2.VideoCapture(url)
                    # Try to set buffer size to reduce read errors
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
                    return cap
            except Exception as e:
                print(f"Error extracting YouTube stream: {e}")
                return cv2.VideoCapture(0) # Fallback to local
        else:
             return cv2.VideoCapture(self.source)

    def __del__(self):
        self.running = False
        pass

    def update(self):
        while self.running:
            if self.video.isOpened():
                try:
                    success, frame = self.video.read()
                    if success:
                        # Process Face Detection on FULL RESOLUTION (e.g. 1080p)
                        frame = self.process_faces(frame)
                        
                        with self.lock:
                            # Resize for lighter web streaming (640x480)
                            self.frame = cv2.resize(frame, (640, 480))
                            self.status = "Live"
                        
                        time.sleep(0.01)

                    else:
                        print("Stream ended or failed. Reconnecting...")
                        self.status = "Buffering"
                        self.video.release()
                        time.sleep(1)
                        self.video = self._open_video()
                except Exception as e:
                    print(f"Camera read error: {e}")
                    self.status = "Error"
                    if self.video.isOpened():
                        self.video.release()
                    time.sleep(2)
                    try:
                        self.video = self._open_video()
                    except:
                        pass
            else:
                self.status = "Error"
                time.sleep(2)
                try:
                    self.video = self._open_video()
                except:
                    pass
        
        if self.video.isOpened():
            self.video.release()
            
    # 3. IMPROVEMENT: Blur Detection Helper
    def is_blurry(self, image, threshold=100):
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            fm = cv2.Laplacian(gray, cv2.CV_64F).var()
            return fm < threshold
        except:
            return False

    def compute_dhash(self, image, hash_size=8):
        # Resize to (hash_size + 1, hash_size)
        resized = cv2.resize(image, (hash_size + 1, hash_size))
        # Convert to grayscale
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        
        diff = gray[:, 1:] > gray[:, :-1]
        
        # Convert binary array to hex string
        return hex(int(''.join(['1' if x else '0' for x in diff.flatten()]), 2))[2:]

    def process_faces(self, frame):
        h, w, c = frame.shape
        rects = []

        if self.detector:
            # YuNet Logic
            self.detector.setInputSize((w, h))
            faces = self.detector.detect(frame)
            
            # faces[1] contains detections
            if faces[1] is not None:
                for face in faces[1]:
                    # coords: x, y, w, h, x_re, y_re, x_le, y_le, ...
                    x, y, width, height = int(face[0]), int(face[1]), int(face[2]), int(face[3])
                    confidence = face[-1]
                    
                    # 2. IMPROVEMENT: Tiny Face Filter
                    if width < config.MIN_FACE_SIZE or height < config.MIN_FACE_SIZE:
                        continue 
                    
                    # Ensure boxes are within frame
                    x = max(0, x)
                    y = max(0, y)
                    
                    # Draw - RESTORED RECTANGLE
                    cv2.rectangle(frame, (x, y), (x+width, y+height), (0, 255, 255), 1)
                    # cv2.putText(frame, f"{int(confidence * 100)}%", (x, y - 10), 
                    #        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)
                    
                    rects.append((x, y, x+width, y+height))
        else:
            # Fallback to Haar
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, 1.1, 4)
            for (x, y, w_box, h_box) in faces:
                # Tiny Face Check Fallback
                if w_box < config.MIN_FACE_SIZE or h_box < config.MIN_FACE_SIZE:
                    continue
                    
                rects.append((x, y, x+w_box, y+h_box))
                cv2.rectangle(frame, (x, y), (x+w_box, y+h_box), (0, 255, 0), 2)
        
        self.face_count = len(rects)

        # Update tracker
        objects, obj_bboxes = self.tracker.update(rects)
        
        # Clean up persistence for missing objects
        current_ids = set(objects.keys())
        for existing_id in list(self.id_persistence.keys()):
            if existing_id not in current_ids:
                del self.id_persistence[existing_id]

        # Loop over tracked objects and save...
        for (objectID, centroid) in objects.items():
            # Update Persistence
            self.id_persistence[objectID] = self.id_persistence.get(objectID, 0) + 1
            

            # Draw ID - MOVED ABOVE BOX
            text = f"ID {objectID}"
            # Find the top-left corner of the bbox for this ID if available
            if objectID in obj_bboxes:
                (bx, by, bw, bh) = obj_bboxes[objectID]
                cv2.putText(frame, text, (bx, by - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            else:
                # Fallback to centroid if bbox lost temporarily
                cv2.putText(frame, text, (centroid[0] - 10, centroid[1] - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            
            # cv2.circle(frame, (centroid[0], centroid[1]), 4, (0, 255, 0), -1)
            
            # Save Logic
            if objectID not in self.captured_ids:
                # 4. IMPROVEMENT: Verify Persistence (e.g. must see for 5+ frames)
                if self.id_persistence[objectID] < 5:
                    continue

                try:
                    if objectID in obj_bboxes:
                        box = obj_bboxes[objectID]
                        (startX, startY, endX, endY) = box
                        
                        # 1. Capture Full Frame
                        face_img = frame.copy()
                        
                        # 2. Capture Face Crop (Padded)
                        face_crop_img = None
                        try:
                            # Calculate Padding
                            pad_w = int(width * config.CAPTURE_PADDING_RATIO / 2)
                            pad_h = int(height * config.CAPTURE_PADDING_RATIO / 2)
                            
                            startX_pad = max(0, startX - pad_w)
                            startY_pad = max(0, startY - pad_h)
                            endX_pad = min(w, endX + pad_w)
                            endY_pad = min(h, endY + pad_h)

                            face_crop_img = frame[startY_pad:endY_pad, startX_pad:endX_pad]
                            
                            if face_crop_img is None or face_crop_img.size == 0:
                                print(f"Skipping ID {objectID}: Face crop failed (empty)")
                                continue

                            # 3. IMPROVEMENT: Check Blur on Crop
                            if self.is_blurry(face_crop_img):
                                print(f"Skipping ID {objectID}: Image too blurry")
                                continue 

                            # 4. IMPROVEMENT: Check Duplicate Hash
                            curr_hash = self.compute_dhash(face_crop_img)
                            is_duplicate = False
                            current_time = time.time()
                            
                            # Cleanup old hashes (older than timeout)
                            self.sent_face_hashes = [h for h in self.sent_face_hashes if current_time - h['time'] < config.FACE_HASH_TIMEOUT]
                            
                            min_dist = 100
                            for h_item in self.sent_face_hashes:
                                # Hamming distance
                                dist = bin(int(curr_hash, 16) ^ int(h_item['hash'], 16)).count('1')
                                if dist < min_dist:
                                    min_dist = dist
                                    
                                if dist < config.FACE_HASH_THRESHOLD:
                                    print(f"Skipping ID {objectID}: Duplicate face detected (Dist: {dist} < {config.FACE_HASH_THRESHOLD})")
                                    is_duplicate = True
                                    break
                            
                            if is_duplicate:
                                continue
                            
                            print(f"ID {objectID} Hash Unique (Min Dist: {min_dist}). Proceeding...")
                            
                            # 5. IMPROVEMENT: GLOBAL COOLDOWN
                            if time.time() - self.last_global_alert_time < config.ALERT_COOLDOWN:
                                print(f"Skipping ID {objectID}: Global Cooldown Active")
                                continue
                                
                            # Add to hash list and SAVE
                            self.sent_face_hashes.append({'hash': curr_hash, 'time': current_time})
                            self.save_hashes()
                        except Exception as e:
                            print(f"Error during crop/hash processing for ID {objectID}: {e}")
                            continue # STRICT: If we can't verify hash, do not capture

                        # Proceed to Save
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        
                        # Save Full Frame
                        filename = f"{self.capture_dir}/face_ID{objectID}_{timestamp}_full.jpg"
                        cv2.imwrite(filename, face_img)
                        
                        # Save Crop
                        crop_filename = f"{self.capture_dir}/face_ID{objectID}_{timestamp}_crop.jpg"
                        cv2.imwrite(crop_filename, face_crop_img)

                        print(f"Captured ID {objectID}: {filename}")
                        
                        self.captured_ids.add(objectID)
                        print(f"🔒 ID {objectID} locked. No further captures for this ID.")
                        
                        if self.notifier:
                            self.last_global_alert_time = time.time()
                            threading.Thread(target=self.notifier.send_alert, args=(filename, crop_filename, objectID)).start()
                except Exception as e:
                    print(f"Error processing face ID {objectID}: {e}")
                except Exception as e:
                    print(f"Error processing face ID {objectID}: {e}")

        # Display IDs at the top of the frame
        if objects:
            id_list = ", ".join([str(oid) for oid in objects.keys()])
            cv2.putText(frame, f"Active IDs: {id_list}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        return frame

    def get_frame(self):
        with self.lock:
            if self.frame is None or self.status == "Error":
                # Return black frame with error message
                blank_image = np.zeros((480, 640, 3), np.uint8)
                cv2.putText(blank_image, "Camera Disconnected", (200, 240), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                ret, jpeg = cv2.imencode('.jpg', blank_image)
            else:
                ret, jpeg = cv2.imencode('.jpg', self.frame)
        
        if ret:
            return jpeg.tobytes()
        return None

    def get_stats(self):
        uptime = int(time.time() - self.start_time)
        return {
            "status": self.status,
            "face_count": self.face_count,
            "unique_faces": len(self.captured_ids),
            "uptime": f"{uptime // 60}m {uptime % 60}s"
        }
