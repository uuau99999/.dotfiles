#!/bin/bash
# Spaceman workspaces are independent of native macOS Spaces.
setup_spaceman() {
  local id plugin="$PLUGIN_DIR/spaceman.py"
  local args=()
  for id in {1..10}; do
    args+=(--add item "spaceman.$id" left
      --set "spaceman.$id" drawing=off icon="$((id % 10))"
      padding_left=4 padding_right=4
      icon.font="$FONT:Bold:13.0" icon.padding_left=11 icon.padding_right=7
      icon.color="$WHITE" icon.highlight_color=0xff000000
      label.font="sketchybar-app-font:Regular:16.0" label.y_offset=-1
      label.padding_left=0 label.padding_right=11
      label.color="$GREY" label.highlight_color=0xff000000 label.shadow.drawing=off
      background.color=0xffffffff background.height=25 background.corner_radius=12
      background.border_width=0 background.drawing=off
      click_script="/opt/homebrew/bin/spaceman ctl switch $id && sketchybar --trigger spaceman_changed")
  done
  # Keep the refresh driver alive even when every workspace is hidden.
  sketchybar "${args[@]}" --add event spaceman_changed \
    --add item spaceman.refresh left --set spaceman.refresh drawing=off \
    updates=on update_freq=1 script="python3 '$plugin'" \
    --subscribe spaceman.refresh front_app_switched display_change system_woke spaceman_changed
  SENDER=forced python3 "$plugin"
}
setup_spaceman
