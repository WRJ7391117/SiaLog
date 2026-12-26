# Run with /bin/zsh control.zsh dialogue PAGE_ID TITLE [empty] | end PAGE_ID | status [PAGE_ID] | start [title] | stop.
emulate -L zsh
base=$(/usr/bin/getconf DARWIN_USER_TEMP_DIR) || exit 1
runtime=${base%/}/skydive-page-voice-recovery-v1
case "${1:-status}" in
    start)
        # Foreground only. The listener takes the same lock as Script Editor.
        exec /usr/bin/osascript -l JavaScript "${0:A:h}/listener.js" current "${2:-}"
        ;;
    status|dialogue|end)
        exec /usr/bin/python3 -B "${0:A:h}/control.py" "$runtime" "$@"
        ;;
    stop)
        if [[ -d "$runtime" ]]; then
            : > "$runtime/stop" || exit 1
            print '{"status":"stop-requested","role":"unknown","length":0}'
        else
            print '{"status":"no-runtime-in-this-temp-directory","role":"unknown","length":0}'
        fi
        ;;
    *) exit 2 ;;
esac
