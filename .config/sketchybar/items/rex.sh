#!/bin/bash
# The same script forwards mouse events and starts the listener on demand.
setup_rex() {
  local BG0="${BG0:-0xff1e1e2e}"
  local script="python3 '$PLUGIN_DIR/rex_agents.py'" row
  # Right items are laid out in insertion order from the right edge.
  local args=(--add item rex.duration right --set rex.duration
    script="$script" drawing=off width=0 align=right padding_left=0 padding_right=0
    icon.drawing=off label.font="OpenMono Nerd:Bold:12.0" label.color=0xffcad3f5
    label.padding_left=0 label.padding_right=12 label.shadow.drawing=off
    --subscribe rex.duration mouse.entered mouse.exited mouse.scrolled
    --add item rex.agents right --set rex.agents
    script="$script" updates=on update_freq=30
    icon=":terminal:" label="Rex" icon.font="sketchybar-app-font:Regular:16.0"
    icon.padding_left=11 icon.padding_right=5 label.padding_left=2 label.padding_right=12
    label.shadow.drawing=off label.font="OpenMono Nerd:Bold:13.0"
    background.height=25 background.corner_radius=12 background.border_width=0
    background.color="$BG0" padding_left=6 padding_right=10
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
  args+=(--add bracket rex.summary rex.duration rex.agents "${groups[@]}" --set rex.summary
    background.color=0xff363b52 background.height=25 background.corner_radius=12
    background.border_width=0 background.drawing=off
    popup.align=center popup.height=27 popup.background.color="$BG0"
    popup.background.border_width=0 popup.background.corner_radius=12)
  # All dashboard lines share the same hover and scroll handlers.
  local line name
  local lines=(overview stats)
  for row in {0..6}; do
    lines+=("row.$row" "title.$row" "message.$row")
  done
  lines+=(fold)
  for row in {0..6}; do
    lines+=("rest.$row")
  done
  lines+=(history recent.0 recent.1 recent.2)
  for line in "${lines[@]}"; do
    name="rex.$line"
    args+=(--add item "$name" popup.rex.summary --set "$name"
      script="$script" drawing=off updates=on width=410
      background.height=28 background.corner_radius=0 background.border_width=0
      icon.drawing=off label.padding_left=15 label.padding_right=12 label.shadow.drawing=off
      label.font="SF Pro:Medium:13.0"
      --subscribe "$name" mouse.entered mouse.exited mouse.scrolled)
    case "$line" in
      row.*|rest.*)
        args+=(--set "$name" icon.drawing=on icon.padding_left=14 icon.padding_right=8
          label.font="SF Pro:Semibold:12.0" label.padding_left=0) ;;
      overview|history|recent.*)
        # Fixed columns keep durations aligned independently of title length.
        args+=(--set "$name" icon.drawing=on icon.align=left icon.padding_left=15
          icon.padding_right=0 icon.shadow.drawing=off label.align=right
          label.padding_left=0 label.padding_right=15 label.color=0xffa5adcb)
        if [[ "$line" == recent.* ]]; then
          args+=(--set "$name" icon.width=310 label.width=70
            icon.font="SF Pro:Medium:12.0" label.font="OpenMono Nerd:Bold:12.0")
        else
          args+=(--set "$name" icon.width=220 label.width=160
            icon.font="SF Pro:Bold:13.0" label.font="SF Pro:Medium:12.0"
            background.color=0xff292e42 background.drawing=on)
        fi ;;
      stats|fold)
        args+=(--set "$name" label.font="SF Pro:Semibold:12.0"
          background.color=0xff292e42 background.drawing=on label.color=0xffcad3f5) ;;
      message.*)
        args+=(--set "$name" label.font="SF Pro:Medium:12.0" label.color=0xffa5adcb) ;;
    esac
  done
  sketchybar "${args[@]}"
  SENDER=forced python3 "$PLUGIN_DIR/rex_agents.py"
}
setup_rex
