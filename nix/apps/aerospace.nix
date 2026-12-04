{...}: {
  home.file = {
    ".config/aerospace/aerospace.toml".text = ''
# Two workspaces:
#   1 - every app except Rex, floating so windows may overlap
#   2 - Rex only, tiled
#
# AeroSpace 0.21.3. This file is deployed read-only by home-manager:
# edit it in the repo and run darwin-rebuild switch.

config-version = 2

start-at-login = true
persistent-workspaces = ["1", "2"]

enable-normalization-flatten-containers = true
enable-normalization-opposite-orientation-for-nested-containers = true

accordion-padding = 30
default-root-container-layout = 'tiles'
default-root-container-orientation = 'auto'

key-mapping.preset = 'qwerty'

# Follow the focused monitor with the mouse. Window-level move-mouse is left
# out on purpose: it fights terminal mouse selection.
on-focused-monitor-changed = ['move-mouse monitor-lazy-center']

after-startup-command = ['exec-and-forget sketchybar']

exec-on-workspace-change = ['/bin/bash', '-c',
    'sketchybar --trigger aerospace_workspace_change FOCUSED_WORKSPACE=$AEROSPACE_FOCUSED_WORKSPACE PREV_WORKSPACE=$AEROSPACE_PREV_WORKSPACE'
]

[gaps]
inner.horizontal = 16
inner.vertical = 16
outer.left = 16
outer.bottom = 16
outer.right = 16
outer.top = [{monitor."Built-in Retina Display" = 20}, 48]

[mode.main.binding]
# Workspaces
alt-1 = 'workspace 1'
alt-2 = 'workspace 2'
alt-shift-1 = 'move-node-to-workspace 1'
alt-shift-2 = 'move-node-to-workspace 2'
alt-tab = 'workspace-back-and-forth'

# Layout
alt-slash = 'layout tiles horizontal vertical'
alt-comma = 'layout accordion horizontal vertical'
alt-ctrl-shift-f = 'layout floating tiling'
alt-ctrl-f = 'fullscreen'

# alt+h/j/k/l are intentionally unbound here: Rex uses them for panes and
# tabs. Move joins stay because Rex does not bind alt+shift+h/j/k/l.
alt-shift-h = 'move left'
alt-shift-j = 'move down'
alt-shift-k = 'move up'
alt-shift-l = 'move right'

alt-shift-semicolon = 'mode service'
alt-shift-r = 'mode resize'

[mode.resize.binding]
h = 'resize width -50'
j = 'resize height +50'
k = 'resize height -50'
l = 'resize width +50'
b = 'balance-sizes'
minus = 'resize smart -50'
equal = 'resize smart +50'
enter = 'mode main'
esc = 'mode main'

[mode.service.binding]
esc = ['reload-config', 'mode main']
r = ['flatten-workspace-tree', 'mode main']
f = ['layout floating tiling', 'mode main']
backspace = ['close-all-windows-but-current', 'mode main']

alt-shift-h = ['join-with left', 'mode main']
alt-shift-j = ['join-with down', 'mode main']
alt-shift-k = ['join-with up', 'mode main']
alt-shift-l = ['join-with right', 'mode main']

# Rex goes to workspace 2. Every other window becomes floating on workspace 1.
# The first matching callback stops the chain, so the Rex rule must stay first.
[[on-window-detected]]
if.app-id = 'com.superlogical.rex'
run = 'move-node-to-workspace --focus-follows-window 2'

[[on-window-detected]]
if = 'true'
run = ['layout floating', 'move-node-to-workspace --focus-follows-window 1']
    '';
  };
}
