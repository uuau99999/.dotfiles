{...}:
{
  # rex 终端复用器配置。
  # 通过 home.file 部署为 symlink 到 ~/.config/rex/。
  #
  # 注意:init.lua 部署为只读 symlink 后,Rex 无法自行写回该文件。
  # 今后改配置请改本仓库中的 .config/rex/init.lua 再 rebuild。
  home.file.".config/rex/init.lua".source = ../../.config/rex/init.lua;
}
