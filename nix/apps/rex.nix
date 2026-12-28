{ lib, pkgs, ... }:
{
  # rex 终端复用器配置。
  # 通过 home.file 部署为 symlink 到 ~/.config/rex/。
  #
  # 注意:init.lua 部署为只读 symlink 后,Rex 无法自行写回该文件。
  # 今后改配置请改本仓库中的 .config/rex/init.lua 再 rebuild。
  home.file.".config/rex/init.lua".source = ../../.config/rex/init.lua;

  home.file.".config/rex/title-rule.md".source = ../../.config/rex/title-rule.md;
  home.file.".local/bin/rex-title" = {
    source = ../../.config/rex/rex-title;
    executable = true;
  };

  home.file.".local/bin/ai" = {
    source = ../../.config/rex/ai;
    executable = true;
  };
  home.file.".local/bin/rex_dispatch.py".source = ../../.config/sketchybar/plugins/rex_dispatch.py;

  home.file.".local/bin/rex-worktree" = {
    source = ../../.config/rex/rex-worktree;
    executable = true;
  };

  home.activation.rexTitleRules = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${pkgs.python3}/bin/python3 "$HOME/.local/bin/rex-title" --install-rules
  '';
}
