-- Rex configuration migrated from tmux and Herdr.
-- Prefix is ctrl+q. prefix+f/p open shell pickers in floating layers.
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

-- Remote session.select can leave the previous floating block out of
-- focus history. The picker records both endpoints of its successful switch.
local function picker_peer(current)
  local file = io.open(home .. "/.config/rex/picker-pair", "r")
  if not file then return end
  local a, b = file:read("*l"), file:read("*l")
  file:close()
  local target
  if current == a then target = b elseif current == b then target = a end
  if not target or target == current then return end
  local list = rex.call("session.list", {})
  for _, session in ipairs((list and list.sessions) or {}) do
    if session.session_id == target then return target end
  end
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

    local peer = picker_peer(current)
    if peer then
      rex.client.queue("session.select", { session_id = peer })
      return
    end

    -- Omit cursor so repeated presses toggle instead of walking back.
    local r, err = rex.call("focus_history.reverse", {
      not_session_id = current,
    })
    if not r then error(err or "focus_history.reverse failed", 0) end
    if not r.reversed or not r.session_id or r.session_id == current then return end
    rex.client.queue("session.select", { session_id = r.session_id })
  end,
}

-- Sessions: toggle last session, pick, create by Git repo, rename, close.
rex.bind("ctrl+q>l", "last_session")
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

-- Pickers belong to the active window: floating layers are scoped to a
-- window, so a picker opened in another tab must not move focus back there.
local function find_window_floating_layer(view, window_id, label)
  for _, window in ipairs((view and view.windows) or {}) do
    if not window_id or window.window_id == window_id then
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

local function read_first_line(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local line = f:read("*l")
  f:close()
  return line or ""
end

-- Always resolve the invoking pane's cwd again, even in a reused window.
local function worktree_command(cwd, ref)
  local argv = { home .. "/.local/bin/rex-worktree", cwd }
  if ref then argv[#argv + 1] = ref end
  local result, err = rex.exec(argv, { timeout = ref and 120 or 10 })
  if not result or not result.ok then
    error((result and result.stderr) or err or "Worktree command failed", 0)
  end
  return result.stdout
end

rex.action{
  name = "open_branch_worktree",
  title = "Git: Open Branch Worktree",
  category = "Git",
  run = function()
    local cwd = current_pwd()
    if not cwd or cwd == "" then
      local process = rex.block.call("com.superlogical.terminal", "process", {})
      cwd = process and process.foreground and process.foreground.cwd
    end
    if not cwd or cwd:sub(1, 1) ~= "/" then error("No local terminal directory", 0) end
    local items = {}
    for ref, title, detail in worktree_command(cwd):gmatch("([^\t\n]+)\t([^\t\n]+)\t([^\n]+)") do
      items[#items + 1] = { id = ref, title = title, subtitle = detail }
    end
    local ref = rex.ui.pick{ title = "Git Worktrees", placeholder = "Filter branches", items = items }
    if not ref then return end
    local target, label, cache = worktree_command(cwd, ref):match("^([^\t]+)\t([^\t]+)\t([^\n]+)")
    if not target then error("Invalid worktree response", 0) end

    -- Labels can collide across repositories. Reuse only our exact path's live session.
    local previous = read_first_line(cache)
    if previous then
      local list, err = rex.call("session.list", {})
      if not list then error(err or "session.list failed", 0) end
      for _, session in ipairs(list.sessions or {}) do
        if session.session_id == previous and session.label == label then
          rex.client.queue("session.select", { session_id = previous })
          return
        end
      end
    end
    local created, err = rex.call("session.create", {
      label = label,
      initial_windows = { {
        layout = rex.layout.block{
          flavor = "com.superlogical.terminal.shell",
          options = { cwd = target },
        },
      } },
    })
    if not created then error(err or "session.create failed", 0) end
    local file = io.open(cache, "w")
    if file then
      file:write(created.session_id, "\n")
      file:close()
    end
    rex.client.queue("session.select", { session_id = created.session_id })
  end,
}
rex.bind("ctrl+q>w", "open_branch_worktree")

local function picker_idle_path(block_id)
  local name = string.gsub(block_id, ":", "_")
  return home .. "/.cache/rex-picker/" .. name .. ".idle"
end

local function picker_expected_idle()
  local version = read_first_line(home .. "/.config/tmux/tmux-sessionizer.version")
  return "idle:" .. (version or "")
end

-- prefix+f/p open shell pickers in floating layers. A finished picker stays
-- alive, minimized, and waits for the next trigger so its layer, terminal and
-- shell are reused. pick_git_session stays defined above, unbound, so the
-- native palette can be restored later.
local function open_shell_picker(ctx, label, mode)
  local view = rex.session.view{}
  local session_id = (view and view.session_id) or (ctx and ctx.session_id)
  local window_id = view and view.active_window_id
  local _, layer = find_window_floating_layer(view, window_id, label)
  if layer then
    local block = layer.blocks and layer.blocks[1]
    local block_id = block and block.block_id
    local idle_state = block_id and read_first_line(picker_idle_path(block_id))
    local expected_idle = picker_expected_idle()
    local stale = idle_state ~= nil
      and idle_state:sub(1, 5) == "idle:"
      and idle_state ~= expected_idle

    if stale then
      local closed, close_err = rex.session.close_layer{
        session_id = session_id,
        layer_id = layer.layer_id,
      }
      if not closed then error(close_err or (label .. ": close stale layer failed"), 0) end
      if block_id then os.remove(picker_idle_path(block_id)) end
    elseif layer.state == "minimized" and block_id and idle_state == expected_idle then
      local ok, err = rex.session.set_layer_state{
        layer_id = layer.layer_id,
        state = "normal",
        focus = true,
      }
      if not ok then error(err or (label .. ": focus failed"), 0) end
      local sent, send_err = rex.call("block.event", {
        session_id = session_id,
        block_id = block_id,
        event = {
          type = "paste",
          payload = { text = "x\n" },
        },
      })
      if sent then return end
      rex.log("warn", label .. ": trigger failed: " .. tostring(send_err))
      rex.session.close_layer{
        session_id = session_id,
        layer_id = layer.layer_id,
      }
      os.remove(picker_idle_path(block_id))
      -- Fall through and create a fresh picker layer.
    else
      local ok, err = rex.session.set_layer_state{
        layer_id = layer.layer_id,
        state = "normal",
        focus = true,
      }
      if not ok then error(err or (label .. ": focus failed"), 0) end
      return
    end
  end

  local command = {
    "bash",
    home .. "/.config/tmux/tmux-sessionizer",
    mode,
    "--persistent",
  }
  if session_id and session_id ~= "" then
    command[#command + 1] = "--session-id"
    command[#command + 1] = session_id
  end

  -- session.new_layer has no animation flag. Rex config settings via rex.set
  -- are resume rules only; floating-layer motion is an app setting.
  local r, err = rex.session.new_layer{
    bounds = { 0.04, 0.04, 0.92, 0.92 },
    focus = true,
    window_id = window_id,
    layout = rex.layout.block{
      flavor = "com.superlogical.terminal.shell",
      options = {
        command = command,
        shell = "none",
        cwd = current_pwd(),
      },
    },
  }
  if not r then error(err or (label .. ": new_layer failed"), 0) end
  if r.block_ids and r.block_ids[1] then
    rex.session.set_block_label{ block_id = r.block_ids[1], label = label }
  end
end

rex.action{
  name = "open_session_picker",
  title = "Session: Pick Existing Session (fzf)",
  category = "Session",
  run = function(ctx) open_shell_picker(ctx, "session-picker", "--rex-sessions") end,
}

rex.action{
  name = "open_sessionizer",
  title = "Session: Open Git Sessionizer",
  category = "Session",
  run = function(ctx) open_shell_picker(ctx, "sessionizer", "--rex") end,
}

rex.action{
  name = "open_agent_picker",
  title = "Agent: Pick Task (fzf)",
  category = "Agent",
  run = function(ctx) open_shell_picker(ctx, "agent-picker", "--rex-tasks") end,
}

local function bind_agent_jump(key, mode)
  local name = "agent_" .. mode
  rex.action{
    name = name,
    title = "Agent: " .. mode,
    category = "Agent",
    run = function()
      local view = rex.session.view{}
      local current = ""
      for _, window in ipairs(view.windows or {}) do
        if window.window_id == view.active_window_id then
          current = window.focused_block_id or ""
          break
        end
      end
      -- Only enqueue the jump here. Calling Rex back during rex.exec can deadlock.
      local r = rex.exec({ "/usr/bin/python3", home .. "/.config/sketchybar/plugins/rex_agents.py",
        "tasks", mode, current }, { timeout = 3 })
      if not r or not r.ok then error("Check the SketchyBar Rex listener", 0) end
    end,
  }
  rex.bind("ctrl+q>" .. key, name)
end

rex.action{
  name = "open_agent_overview",
  title = "Agent: Show Recent Activity",
  category = "Agent",
  run = function(ctx) open_shell_picker(ctx, "agent-overview", "--rex-overview") end,
}
rex.bind("ctrl+q>a", "open_agent_overview")
bind_agent_jump("shift+a", "previous")
bind_agent_jump("d", "unread")
rex.bind("ctrl+q>j", "open_agent_picker")
rex.bind("ctrl+q>f", "open_session_picker")
rex.bind("ctrl+q>p", "open_sessionizer")
rex.bind("ctrl+q>g", "toggle_gitu")
rex.bind("ctrl+q>n", "toggle_nvim")
rex.bind("ctrl+q>m", "toggle_scratch_terminal")
