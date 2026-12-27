
#!/bin/bash

pids=()

cleanup() {
    echo
    echo "Stopping processes..."

    for pid in "${pids[@]}"; do
        kill "$pid" 2>/dev/null
    done

    wait
    echo "All processes stopped"
}

trap cleanup SIGINT SIGTERM EXIT

echo "Loading camera driver..."
sudo modprobe uvcvideo
sleep 1

echo "Starting camera feed..."

mpv \
    --no-config \
    --input-default-bindings=no \
    --input-vo-keyboard=no \
    --input-cursor=no \
    --fullscreen \
    --no-border \
    --profile=low-latency \
    --untimed \
    --demuxer-lavf-format=v4l2 \
    --demuxer-lavf-o=video_size=1920x1080 \
    --demuxer-lavf-o=framerate=60 \
    --demuxer-lavf-o=input_format=mjpeg \
    av://v4l2:/dev/video2 &

pids+=("$!")

echo "Starting Python input handler..."

sudo -E .venv/bin/python -m src.main \
    --reconnect \
    --mouse \
    --global \
    --mouse-grab \
    --keybind configs/current_keymap.yaml &

pids+=("$!")

echo "Both processes started."

wait
