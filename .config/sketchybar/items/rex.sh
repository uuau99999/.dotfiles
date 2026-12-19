#!/bin/bash
# The same script forwards mouse events and starts the listener on demand.
setup_rex() {
  local BG0="${BG0:-0xff1e1e2e}"
  local script="python3 '$PLUGIN_DIR/rex_agents.py'" row
  local args=(--add item rex.agents right --set rex.agents
    script="$script" updates=on update_freq=30
    icon=":terminal:" label="Rex" icon.font="sketchybar-app-font:Regular:16.0"
    icon.padding_left=11 icon.padding_right=5 label.padding_left=2 label.padding_right=12
    label.shadow.drawing=off label.font="OpenMono Nerd:Bold:13.0"
    background.height=25 background.corner_radius=12 background.border_width=0
    background.color="$BG0" padding_left=6 padding_right=10
    popup.align=right popup.height=27 popup.background.color="$BG0"
    popup.background.border_width=0 popup.background.corner_radius=12
    --subscribe rex.agents mouse.entered mouse.exited mouse.scrolled)
  # App-font ligatures and numeric counts require separate text fields.
  local groups=()
  for row in {0..7}; do
    groups+=("rex.idle.$row")
    args+=(--add item "rex.idle.$row" right --set "rex.idle.$row"
      script="$script" drawing=off padding_left=0 padding_right=0
      icon.padding_left=9 icon.padding_right=4 label.padding_left=0 label.padding_right=3
      label.font="OpenMono Nerd:Bold:12.0" label.color=0xffcad3f5 label.shadow.drawing=off
      --subscribe "rex.idle.$row" mouse.entered mouse.exited mouse.scrolled)
  done
  args+=(--add bracket rex.summary rex.agents "${groups[@]}" --set rex.summary
    background.color=0xff363b52 background.height=25 background.corner_radius=12
    background.border_width=0 background.drawing=off)
  # Each line gets its own label so the logo can use the app font.
  local line name
  for row in {0..6}; do
    for line in row title; do
      name="rex.$line.$row"
      args+=(--add item "$name" popup.rex.agents --set "$name"
        script="$script" drawing=off updates=on width=374
        background.height=27 background.corner_radius=0 background.border_width=0
        label.padding_right=16 label.shadow.drawing=off
        --subscribe "$name" mouse.entered mouse.exited mouse.scrolled)
      if [[ "$line" == row ]]; then
        args+=(--set "$name" icon.padding_left=14 icon.padding_right=8 icon.y_offset=-3
          label.font="SF Pro:Semibold:12.0" label.padding_left=0 label.y_offset=-3)
      else
        args+=(--set "$name" icon.drawing=off label.padding_left=14
          label.font="SF Pro:Medium:13.0" label.y_offset=3)
      fi
    done
  done
  sketchybar "${args[@]}"
  SENDER=forced python3 "$PLUGIN_DIR/rex_agents.py"
}
setup_rex
