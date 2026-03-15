import cv2
import os
import time



cap = cv2.VideoCapture("rtsp://sa:dC++Ps@192.168.178.31:554/live/ch0", cv2.CAP_FFMPEG)

if not cap.isOpened():
    print('Cannot open RTSP stream')
    exit(-1)

frame_width = int(cap.get(3))
frame_height = int(cap.get(4))
fps = cap.get(cv2.CAP_PROP_FPS)
#fps = 3

# video_codec = cv2.VideoWriter_fourcc(*'mp4v')
# video_output = cv2.VideoWriter('extracted_frames/captured_video.mp4', video_codec, fps, (frame_width, frame_height))

# start timer
start_time = time.time()
i = 0
# Capture video from camera per 60 seconds
while (int(time.time() - start_time) < 10):
    ret, frame = cap.read()
    i = i + 1
    if ret == True and i % fps == 0:
        resized_image = cv2.resize(frame, (640,360), dst=None, fx=None, fy=None, interpolation=cv2.INTER_AREA)
        cv2.imwrite(f'uploads/current_frame{i}.jpg', resized_image, [cv2.IMWRITE_JPEG_QUALITY, 30])
        #video_output.write(frame)
        #cv2.imshow("Video Recording", frame)
        # if cv2.waitKey(1) & 0xFF == ord('q'):
        #     break
    # else:
    #     break



cap.release()
#video_output.release()
cv2.destroyAllWindows()
print('Video was saved!')