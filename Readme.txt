================================================================================
DOCUMENTATION: ImageServerApp.py and tasks.py
================================================================================

PROJECT OVERVIEW
----------------
This project implements a real-time person detection system using YOLOv8 that:
- Captures snapshots from an IP camera
- Analyzes images for person detection
- Integrates with Home Assistant for event notifications
- Uses Redis/RQ for asynchronous job processing

================================================================================
FILE: ImageServerApp.py
================================================================================

PURPOSE
-------
Flask web server that handles camera snapshot capture and initiates analysis jobs.

KEY COMPONENTS
--------------

1. Config Class
   - Loads required environment variables: CAMERA_USER, CAMERA_PASSWORD, HA_TOKEN
   - Configures camera connection settings
   - Sets snapshot storage paths
   - Raises ValueError if required environment variables are missing

2. Flask Routes

   a) /health (GET)
      - Health check endpoint
      - Returns: {"status": "ok"} with HTTP 200
      
   b) /snap (GET)
      - Main snapshot capture endpoint
      - Captures multiple snapshots from camera
      - Process:
        1. Fetches image from camera using configured credentials
        2. Saves image with timestamp to snapshot folder
        3. Enqueues analysis job to Redis RQ queue
        4. Returns count of successfully captured images

CONFIGURATION
-------------
Environment Variables Required:
  - CAMERA_USER: Username for camera authentication
  - CAMERA_PASSWORD: Password for camera authentication
  - HA_TOKEN: Bearer token for Home Assistant API
  - SNAPSHOT_FOLDER: Path to save snapshots (default: /home/sa/git/src/uploads)
  - HA_DEST_FOLDER: Path for detected person images (default: /mnt/HA/media/eingang)

Fixed Configuration:
  - Camera URL: http://192.168.178.31:8899/api/v1/snap.cgi
  - Home Assistant Event Endpoint: http://192.168.178.139:8123/api/events/person_am_eingang
  - Records Count: 6 snapshots per request
  - Delay Between Snapshots: 1 second

EXTERNAL DEPENDENCIES
---------------------
  - Flask: Web server framework
  - Redis: Message queue backend
  - RQ (Redis Queue): Job queue management
  - requests: HTTP client for camera and HA communication
  - tasks: Local module containing analyze_and_callback function

SERVER STARTUP
--------------
- Host: 0.0.0.0 (all interfaces)
- Port: 5000
- Creates /mnt/HA/media/eingang directory if it doesn't exist

================================================================================
FILE: tasks.py
================================================================================

PURPOSE
-------
Asynchronous task handler for person detection analysis using YOLO model.
Processes images queued by ImageServerApp.py and sends results to Home Assistant.

KEY FUNCTIONS
-------------

1. analyze_and_callback(file_path, callback_url)
   
   Analyzes a single image for person detection.
   
   Parameters:
     - file_path: Path to the image file to analyze
     - callback_url: Home Assistant event endpoint URL
   
   Process:
     1. Loads YOLO model (yolo26m.pt)
     2. Runs inference on CPU only
     3. Filters results to detect persons only (class 0)
     4. If persons detected:
        - Copies image to HA_DEST_FOLDER
        - Sends Home Assistant event with image path
     5. Logs all steps to console
   
   Notes:
     - Model is 7MB in size
     - Automatically downloads on first run
     - Uses CPU mode (no GPU support required)

2. send_home_assistant_event(file_path, ha_end_point)
   
   Sends event notification to Home Assistant when persons are detected.
   
   Parameters:
     - file_path: Path to detected person image
     - ha_end_point: Home Assistant API event endpoint
   
   Process:
     1. Constructs request headers with Bearer token authentication
     2. Creates JSON payload with image path
     3. POSTs to Home Assistant event endpoint
     4. Logs response status
   
   Authentication:
     - Uses HA_TOKEN environment variable for Bearer authentication
     - Content-Type: application/json

YOLO MODEL DETECTION
--------------------
- Model: yolo26m.pt (YOLOv8m variant)
- Detection Target: Class 0 (Persons only)
- Processing: CPU-based (no GPU acceleration)
- Input: Image file path
- Output: Boolean indicating presence of persons

WORKFLOW INTEGRATION
--------------------
1. ImageServerApp.py captures snapshots
2. Each snapshot is enqueued as analyze_and_callback job
3. Redis RQ worker picks up job and calls analyze_and_callback
4. If persons detected:
   - Image copied to Home Assistant media directory
   - Event sent to Home Assistant with image path
5. Home Assistant can trigger automations based on person_am_eingang event

ENVIRONMENT VARIABLES
---------------------
Required:
  - HA_TOKEN: Bearer token for Home Assistant API authentication

Optional:
  - HA_DEST_FOLDER: Destination for detected person images 
    (default: /mnt/HA/media/eingang)

EXTERNAL DEPENDENCIES
---------------------
  - ultralytics: YOLOv8 model framework
  - cv2 (OpenCV): Image processing
  - requests: HTTP client for Home Assistant communication
  - shutil: File operations (copy)
  - os: Environment variable access and path operations
  - time: Timestamp functionality

================================================================================
SYSTEM ARCHITECTURE
================================================================================

Sequence Flow:
1. Client (e.g HomeAssistant on motion detection) calls /snap endpoint on ImageServerApp
2. App captures 6 snapshots from camera (1 second delay between each)
3. Each snapshot is saved with timestamp
4. Each snapshot is enqueued to Redis RQ queue
5. RQ worker executes analyze_and_callback for each job
6. If persons detected, image is copied to HA media folder
7. Home Assistant event is sent with image path
8. Home Assistant can trigger automations (notifications, etc.)

Queue Management:
- Message Broker: Redis
- Queue Manager: RQ (Redis Queue)
- Worker: Processes jobs asynchronously

================================================================================
NOTES AND CONSIDERATIONS
================================================================================

- Ensure Redis is running and accessible for queue operations
    => call: rq worker (call it once or mutiple time)
- Camera credentials must be valid for snapshot capture
- Home Assistant API token must have permission to post events
- YOLOv8 model is downloaded automatically on first run (~7MB)
- CPU-based detection may take several seconds per image
- Output folder permissions must allow file writing
- Consider disk space for snapshot storage

================================================================================
Installation Summary:

1. Create and activate a virtual environment
  python -m venv venv
  source venv/bin/activate  # Linux/macOS
  # venv\Scripts\activate   # Windows

2. Install dependencies
  pip install -r requirements.txt

3. set environment by
  source settings
  e.g: 
  export CAMERA_USER=<camera username>
  export CAMERA_PASSWORD=<camera password>
  export HA_DEST_FOLDER=/mnt/HA/media/eingang
  export HA_TOKEN=<HA Long Live Token>
  export SNAPSHOT_FOLDER=/tmp/uploads

4. Start the RQ worker
  nohup rq worker 2> /dev/null >> ~/git/PersonDetection/rq_worker.log &

Monitor queue processing::
  watch -n 1 'rq info'

5. Verify the rest_endpoint in Home Assistant Check the configuration file:
  \\<IP_HA>\addon_configs\a0d7b954_appdaemon\apps\apps.yaml
Ensure the rest_endpoint points to the ImageServer.

6. Start the ImageServer
  nohup python ImageServerApp.py > imgServer.log &
