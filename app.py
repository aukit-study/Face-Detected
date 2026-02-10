from flask import Flask, render_template, Response, jsonify, send_from_directory, request
from camera import VideoCamera
import time
import threading
import os

app = Flask(__name__)

# Global camera instance
video_camera = None

def get_camera():
    global video_camera
    if video_camera is None:
        video_camera = VideoCamera()
    return video_camera

@app.route('/')
def index():
    return render_template('index.html')

def gen(camera):
    while True:
        frame = camera.get_frame()
        if frame:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n\r\n')
        else:
            time.sleep(0.1)

@app.route('/video_feed')
def video_feed():
    return Response(gen(get_camera()),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/stats')
def stats():
    camera = get_camera()
    return jsonify(camera.get_stats())

@app.route('/api/gallery')
def gallery_api():
    # List all files in captured_faces
    capture_dir = "captured_faces"
    if not os.path.exists(capture_dir):
        return jsonify([])
    
    files = sorted(os.listdir(capture_dir), reverse=True)
    # Filter for images and return top 12
    images = [f for f in files if f.endswith(('.jpg', '.jpeg', '.png'))][:12]
    return jsonify(images)

@app.route('/captured_faces/<filename>')
def served_captured_face(filename):
    return send_from_directory('captured_faces', filename)

@app.route('/api/gallery/<filename>', methods=['DELETE'])
def delete_face(filename):
    try:
        # Security check: ensure filename is just a basename
        filename = os.path.basename(filename)
        file_path = os.path.join("captured_faces", filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            return jsonify({"success": True, "message": "File deleted"})
        else:
            return jsonify({"success": False, "message": "File not found"}), 404
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/api/gallery/clear', methods=['POST'])
def clear_gallery():
    try:
        capture_dir = "captured_faces"
        if os.path.exists(capture_dir):
            for f in os.listdir(capture_dir):
                if f.endswith(('.jpg', '.jpeg', '.png')):
                     os.remove(os.path.join(capture_dir, f))
            
            # Optional: Reset camera captured_ids so it can re-capture everyone
            camera = get_camera()
            if hasattr(camera, 'captured_ids'):
                camera.captured_ids.clear()
                
        return jsonify({"success": True, "message": "All logs cleared and tracker reset"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

import config
@app.route('/api/source', methods=['POST'])
def switch_source():
    data = request.json
    mode = data.get('mode') # 'webcam' or 'cctv'
    
    camera = get_camera()
    
    if mode == 'webcam':
        camera.set_source(config.WEBCAM_ID)
        return jsonify({"success": True, "message": "Switched to Webcam"})
    elif mode == 'cctv':
        camera.set_source(config.CCTV_URL)
        return jsonify({"success": True, "message": "Switched to CCTV"})
    else:
        return jsonify({"success": False, "message": "Invalid mode"}), 400

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)
