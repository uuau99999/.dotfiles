-- Rex configuration migrated from tmux and Herdr.
-- Prefix is ctrl+q. prefix+p opens tmux-sessionizer in a floating layer.
-- The unbound pick_git_session helper still reads ~/.tmux-repo, the same repo
-- list used by the tmux and Herdr sessionizers.

-- tmux: repeat key mode (backs tmux `bind -r`)
rex.mode("repeat", { exclusive = true })
rex.bind("ctrl+q>ctrl+r", "client.mode.enter", { name = "repeat" })
rex.bind("repeat/enter", "client.mode.exit")
rex.bind("repeat/escape", "client.mode.exit")

-- tmux: prefix ctrl+q
rex.bind("ctrl+q>r", "client.config.reload")
rex.bind("ctrl+q>c", "client.tab.new")
rex.bind("ctrl+q>shift+'", "pane.split", { direction = "down" })
rex.bind("ctrl+q>shift+5", "pane.split", { direction = "right" })

-- tmux: copy mode (vim-style scrollback selection) and clipboard paste.
rex.bind("ctrl+q>[", "pane.copy_mode.enter")
rex.bind("ctrl+q>]", "pane.paste")

-- tmux: no-prefix pane navigation (vim-tmux-navigator style, no wrap at edges)
rex.bind("alt+h", "pane.focus", { direction = "left", wrap = false })
rex.bind("alt+l", "pane.focus", { direction = "right", wrap = false })
rex.bind("alt+up", "pane.focus", { direction = "up", wrap = false })
rex.bind("alt+down", "pane.focus", { direction = "down", wrap = false })

-- Herdr: tabs. alt+j / alt+k cycle tabs in the current session; Rex's
-- defaults (ctrl+tab / shift+cmd+[ ]) still work too.
rex.bind("alt+j", "client.tab.next")
rex.bind("alt+k", "client.tab.previous")
rex.bind("ctrl+q>1", "client.tab.goto", { index = 1 })
rex.bind("ctrl+q>2", "client.tab.goto", { index = 2 })
rex.bind("ctrl+q>3", "client.tab.goto", { index = 3 })
rex.bind("ctrl+q>4", "client.tab.goto", { index = 4 })
rex.bind("ctrl+q>5", "client.tab.goto", { index = 5 })
rex.bind("ctrl+q>6", "client.tab.goto", { index = 6 })
rex.bind("ctrl+q>7", "client.tab.goto", { index = 7 })
rex.bind("ctrl+q>8", "client.tab.goto", { index = 8 })
rex.bind("ctrl+q>9", "client.tab.goto", { index = 9 })

-- Session helpers
local home = os.getenv("HOME") or ""

local function expand_home(path)
  if path == "~" then return home end
  if path:sub(1, 2) == "~/" then return home .. path:sub(2) end
  if path:sub(1, 5) == "$HOME" then return home .. path:sub(6) end
  return path
end

local function display_path(path)
  local prefix = home .. "/"
  if path:sub(1, #prefix) == prefix then
    return "~/" .. path:sub(#prefix + 1)
  end
  return path
end

local function repo_roots()
  local roots = {}
  local f = io.open(home .. "/.tmux-repo", "r")
  if not f then return roots end
  for line in f:lines() do
    line = line:match("^%s*(.-)%s*$")
    if line ~= "" and line:sub(1, 1) ~= "#" then
      local dir = expand_home(line)
      local probe = rex.exec({ "test", "-d", dir }, { timeout = 2 })
      if probe and probe.ok then roots[#roots + 1] = dir end
    end
  end
  f:close()
  return roots
end

local function list_git_repos()
  local roots = repo_roots()
  if #roots == 0 then return {} end
  local argv = { "find" }
  for _, root in ipairs(roots) do argv[#argv + 1] = root end
  for _, arg in ipairs({
    "-mindepth", "0", "-maxdepth", "2", "-type", "d",
    "-exec", "test", "-e", "{}/.git", ";", "-prune", "-print",
  }) do
    argv[#argv + 1] = arg
  end
  local r = rex.exec(argv, { timeout = 10 })
  if not r or not r.ok then return {} end
  local seen, repos = {}, {}
  for line in r.stdout:gmatch("[^\n]+") do
    if not seen[line] then
      seen[line] = true
      repos[#repos + 1] = line
    end
  end
  table.sort(repos)
  return repos
end

-- Sessions are not tied to a directory, and a terminal's reported cwd can be
-- any directory the user cd'd into. Match the repo's basename against the
-- session label, which is what pick_git_session creates, instead.
local function find_session_by_label(dir)
  local name = dir:gsub("/+$", ""):match("([^/]+)$")
  local list = rex.call("session.list", {})
  if not list or not list.sessions then return nil end
  for _, session in ipairs(list.sessions) do
    if session.label == name then return session.session_id end
  end
  return nil
end

rex.action{
  name = "pick_git_session",
  title = "Session: Open Git Workspace…",
  category = "Session",
  run = function(ctx)
    local repos = list_git_repos()
    if #repos == 0 then
      rex.log("warn", "pick_git_session: no Git repositories under ~/.tmux-repo roots")
      return
    end

    local items = {}
    for _, dir in ipairs(repos) do
      items[#items + 1] = {
        id = dir,
        title = dir:match("([^/]+)$"),
        subtitle = display_path(dir),
        icon = "branch",
      }
    end

    local dir = rex.ui.pick{
      title = "Git Workspace",
      placeholder = "Filter repositories",
      items = items,
    }
    if dir == nil then return end

    local session_id = find_session_by_label(dir)
    if not session_id then
      local created, err = rex.call("session.create", {
        label = dir:match("([^/]+)$"),
        initial_windows = { {
          window_label = dir:match("([^/]+)$"),
          layout = rex.layout.block{
            flavor = "com.superlogical.terminal.shell",
            options = { cwd = dir },
          },
        } },
      })
      if not created then error(err or "session.create failed", 0) end
      session_id = created.session_id
    end

    rex.client.queue("session.select", { session_id = session_id })
  end,
}

-- Toggle between the two most recently used sessions. Consecutive presses
-- swap the same pair and never walk into older sessions. The first press
-- after a switch made by other means (sidebar, cmd+k) asks Rex's focus
-- history for the previous session, then remembers the pair.
local last_session_path = home .. "/.config/rex/last-session"

local function read_last_session()
  local f = io.open(last_session_path, "r")
  if not f then return nil end
  local expect = f:read("*l")
  local other = f:read("*l")
  f:close()
  if expect and other and expect ~= "" and other ~= "" then
    return { expect = expect, other = other }
  end
  return nil
end

local function write_last_session(expect, other)
  local f = io.open(last_session_path, "w")
  if not f then return end
  f:write(expect .. "\n" .. other .. "\n")
  f:close()
end

local function session_exists(session_id)
  local list = rex.call("session.list", {})
  for _, session in ipairs((list and list.sessions) or {}) do
    if session.session_id == session_id then return true end
  end
  return false
end

rex.action{
  name = "last_session",
  title = "Session: Go to Last Session",
  category = "Session",
  run = function(ctx)
    local current = ctx.session_id
    if not current then
      local view = rex.call("session.view", {})
      current = view and view.session_id
    end
    if not current then return end

    local state = read_last_session()
    local target
    if state and state.expect == current
        and state.other ~= current and session_exists(state.other) then
      target = state.other
    else
      local r, err = rex.call("focus_history.reverse", {
        not_session_id = current,
      })
      if not r then error(err or "focus_history.reverse failed", 0) end
      if not r.reversed or not r.session_id then
        rex.log("info", "last_session: no previous session")
        return
      end
      target = r.session_id
    end

    if not session_exists(target) then
      rex.log("warn", "last_session: session is gone: " .. target)
      return
    end

    write_last_session(target, current)
    rex.client.queue("session.select", { session_id = target })
  end,
}

-- session.switch is the Mac action behind cmd+k (Change Session…). Queue it
-- from a config action so the client opens the picker after the prefix
-- sequence has finished.
rex.action{
  name = "switch_session",
  title = "Session: Change Session…",
  category = "Session",
  run = function(ctx)
    rex.client.queue("session.switch")
  end,
}

-- Sessions: toggle last session, pick, create by Git repo, rename, close.
rex.bind("ctrl+q>l", "last_session")
rex.bind("ctrl+q>f", "switch_session")
rex.bind("ctrl+q>,", "session.rename")
rex.bind("ctrl+q>shift+x", "session.close")

-- Pane helpers: gitu, Neovim, and scratch terminal popups.
-- These mirror Herdr's prefix+g / prefix+n / prefix+m, but all three use
-- Rex's floating layers instead of Herdr's pane/popup split.

local function current_pwd()
  local r = rex.block.call("com.superlogical.terminal", "pwd", {})
  local pwd = r and r.pwd
  if not pwd then return nil end
  local path = pwd:match("^file://[^/]*(/.*)$")
  if path then
    return (path:gsub("%%(%x%x)", function(hex)
      return string.char(tonumber(hex, 16))
    end))
  end
  return pwd
end

-- Floating layers belong to a window, but Herdr's popups belong to a
-- workspace. Look across every window in this session so a popup opened in
-- one tab is still the same popup from another tab.
local function find_floating_layer(view, label)
  for _, window in ipairs((view and view.windows) or {}) do
    for _, layer in ipairs(window.layers or {}) do
      if layer.kind == "floating" then
        for _, block in ipairs(layer.blocks or {}) do
          if block.label == label then
            return window, layer
          end
        end
      end
    end
  end
end

local function toggle_floating(label, make_layout)
  local view = rex.session.view{}
  local _, layer = find_floating_layer(view, label)
  if layer then
    if layer.state == "minimized" then
      local ok, err = rex.session.set_layer_state{
        layer_id = layer.layer_id,
        state = "normal",
        focus = true,
      }
      if not ok then error(err or (label .. ": restore failed"), 0) end
    else
      local ok, err = rex.session.set_layer_state{
        layer_id = layer.layer_id,
        state = "minimized",
      }
      if not ok then error(err or (label .. ": minimize failed"), 0) end
    end
    return
  end

  local r, err = rex.session.new_layer{
    bounds = { 0.04, 0.04, 0.92, 0.92 },
    focus = true,
    layout = make_layout(),
  }
  if not r then error(err or (label .. ": new_layer failed"), 0) end
  if r.block_ids and r.block_ids[1] then
    rex.session.set_block_label{ block_id = r.block_ids[1], label = label }
  end
end

rex.action{
  name = "toggle_gitu",
  title = "Window: Toggle gitu",
  category = "Pane",
  run = function(ctx)
    local cwd = current_pwd()
    toggle_floating("gitu", function()
      return rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        options = { command = { "gitu" }, cwd = cwd },
      }
    end)
  end,
}

rex.action{
  name = "toggle_nvim",
  title = "Window: Toggle Neovim",
  category = "Pane",
  run = function(ctx)
    local cwd = current_pwd()
    toggle_floating("nvim", function()
      return rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        options = { command = { "nvim" }, cwd = cwd },
      }
    end)
  end,
}

rex.action{
  name = "toggle_scratch_terminal",
  title = "Window: Toggle Scratch Terminal",
  category = "Pane",
  run = function(ctx)
    local cwd = current_pwd()
    toggle_floating("scratch", function()
      return rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        options = { cwd = cwd },
      }
    end)
  end,
}

-- prefix+p opens the tmux sessionizer in a floating layer. Reuse an already
-- open layer so a second press does not start another picker. pick_git_session
-- stays defined above, unbound, so the native palette can be restored later.
rex.action{
  name = "open_sessionizer",
  title = "Session: Open Git Sessionizer",
  category = "Session",
  run = function(ctx)
    local label = "sessionizer"
    local view = rex.session.view{}
    local _, layer = find_floating_layer(view, label)
    if layer then
      local ok, err = rex.session.set_layer_state{
        layer_id = layer.layer_id,
        state = "normal",
        focus = true,
      }
      if not ok then error(err or (label .. ": focus failed"), 0) end
      return
    end

    -- session.new_layer has no animation flag. Rex config settings via rex.set
    -- are resume rules only; floating-layer motion is an app setting.
    local r, err = rex.session.new_layer{
      bounds = { 0.04, 0.04, 0.92, 0.92 },
      focus = true,
      layout = rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        options = {
          command = { "bash", home .. "/.config/tmux/tmux-sessionizer", "--rex" },
          shell = "none",
          cwd = current_pwd(),
        },
      },
    }
    if not r then error(err or (label .. ": new_layer failed"), 0) end
    if r.block_ids and r.block_ids[1] then
      rex.session.set_block_label{ block_id = r.block_ids[1], label = label }
    end
  end,
}

rex.bind("ctrl+q>p", "open_sessionizer")
rex.bind("ctrl+q>g", "toggle_gitu")
rex.bind("ctrl+q>n", "toggle_nvim")
rex.bind("ctrl+q>m", "toggle_scratch_terminal")
