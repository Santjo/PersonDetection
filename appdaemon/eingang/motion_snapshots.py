import appdaemon.plugins.hass as hass
import requests
from datetime import datetime
import re
import time
import json

class MotionSnapshotCapture(hass.Hass):
    
    def initialize(self):
        """Initialisierung des Apps"""
        self.motion_sensor = self.args.get("motion_sensor")
        self.rest_endpoint = self.args.get("rest_endpoint")
        self.rest_token = self.args.get("rest_token", "")
        self.snapshot_interval = int(self.args.get("snapshot_interval", 5))
        self.snapshot_count = int(self.args.get("snapshot_count", 5))
        
        self.log(f"Motion Snapshot Capture initialized")
        self.log(f"Motion Sensor: {self.motion_sensor}")
        self.log(f"REST Endpoint: {self.rest_endpoint}")
        
        # Test: Kann HA den Endpoint erreichen?
        self.test_connectivity()
        self.listen_state(self.motion_detected, self.motion_sensor)
        self.listen_event(self.send_video, "person_am_eingang")
        # test        
        self.listen_event(self.button_event2, "MQTT_MESSAGE",topic="zigbee2mqtt/Ikea_Taster", namespace="mqtt")

    async def button_event2(self, event_name, data, **kwargs):
        payload = json.loads(data["payload"])
        if 'action' in payload:
            self.log(f"action: {payload['action']}")
            if payload['action'] == "arrow_right_click":
                self.log(f"Test! Starte Snapshot-Capture...")
                await self.run_in_executor(self.startRecording)
            if payload['action'] == "arrow_left_click":
                self.log(f"Dtop Snapshot-Capture...")
                await self.run_in_executor(self.stopRecording)

    def test_connectivity(self):
        """Testet ob der Endpoint erreichbar ist"""
        try:
            self.log(f"Teste Verbindung zu {self.rest_endpoint}...")
            response = requests.get(self.rest_endpoint + '/health', timeout=5 )
            if response.status_code == 200:
                self.log(f"✓ Verbindung zu {self.rest_endpoint} erfolgreich")
            else:
                self.log(f"✗ Server antwortet mit HTTP {response.status_code}", level="WARNING")
        except requests.exceptions.ConnectionError as e:
            self.log(f"✗ VERBINDUNGSFEHLER zu {self.rest_endpoint}: {str(e)}", level="ERROR")
        except requests.exceptions.Timeout:
            self.log(f"✗ TIMEOUT beim Verbindungstest zu {self.rest_endpoint}", level="ERROR")
        except Exception as e:
            self.log(f"✗ Fehler beim Verbindungstest: {str(e)}", level="ERROR")
    
    async def motion_detected(self, entity, attribute, old, new, kwargs):
        """Wird aufgerufen, wenn Bewegung erkannt wird"""
        if new == "on":
            self.log(f"Bewegung erkannt! Starte Snapshot-Capture...")
            await self.run_in_executor(self.startRecording)
        else :
            self.log(f"Bewegungs Erkennung wieder aktiv {new}...")
            await self.run_in_executor(self.stopRecording)


    def startRecording(self):
        try:
            response = requests.get(self.rest_endpoint + "/snap", timeout=15)
            response.raise_for_status()
            self.log("Snapshot Start angefordert..")
            return {'status': 'ok'}
            
        except requests.RequestException as e:
            self.log(f"Start snapshots Anforderung fehlgeschlagen: {e}")
            return {'status': 'error', 'message': str(e)}
    
    def stopRecording(self):
        try:
            response = requests.get(self.rest_endpoint + "/snapStop", timeout=15)
            response.raise_for_status()
            self.log("Snapshot Stop angefordert..")
            return {'status': 'ok'}
            
        except requests.RequestException as e:
            self.log(f"Stop snapshots Anforderung fehlgeschlagen: {e}")
            return {'status': 'error', 'message': str(e)}

    def send_image_mob(self, event_type, data, **kwargs ):        
        self.log(f'Person detected ' + data["img"])        
        notificationdata  = {}
        localImage = data["img"].replace("/mnt/HA/media", "/media/local")
        timeStampStr=re.sub(r'^.*snapshot_(.+)_\d{1,3}.jpg', r'\1', localImage)
        timeStamp=datetime.strptime(timeStampStr, "%Y%m%d_%H%M%S")
        notificationdata["image"] = localImage
        self.call_service(
            "notify/mobile_app_2211133g",
            message=f'Bewegung am Eingang um {timeStamp.strftime("%H:%M:%S, %d.%m.%Y")}',
            title='Person am Eingang',
            data = notificationdata 
        )

    def send_video_mob(self, event_type, data, **kwargs ):        
        self.log(f'Person am Eingang' + data["video"])        
        notificationdata  = {}
        localVideo = data["video"].replace("/mnt/HA/media", "/media/local")
        timeStampStr=re.sub(r'^.*snapshot_(.+)_\d{1,3}.mp4', r'\1', localVideo)
        timeStamp=datetime.strptime(timeStampStr, "%Y%m%d_%H%M%S")
        notificationdata["video"] = localVideo
        self.call_service(
            "notify/mobile_app_2211133g",
            message=f'Bewegung am Eingang um {timeStamp.strftime("%H:%M:%S, %d.%m.%Y")}',
            title='Person am Eingang',
            data = notificationdata 
        )

    def send_video(self, event_type, data, **kwargs ):        
        self.log(f'Person am Eingang' + data["video"])                
        notificationdata  = {}
        localVideo = data["video"].replace("/mnt/HA/media", "/media")
        timeStampStr=re.sub(r'^.*snapshot_(.+)_\d{1,3}.mp4', r'\1', localVideo)
        timeStamp=datetime.strptime(timeStampStr, "%Y%m%d_%H%M%S")
        notificationdata["file"] = localVideo
        notificationdata["verify_ssl"] = True
        notificationdata["caption"] = f'Eingang um {timeStamp.strftime("%H:%M:%S, %d.%m.%Y")}'
        self.call_service(
            "telegram_bot/send_video",
            service_data = notificationdata
        )
        