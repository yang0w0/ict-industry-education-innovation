单R3pilot、固定76原DB文件。仅prepare，所有原件保留；未启动服务或load，ledger33262+hold14640不变。

每文件exclusive全文SHA/长度及gzip解压全文SHA/长度已核验，保留目录、原raw/HTTP/错误/failed/checkpoint等非DB字节。原历史close时无per-file内容账本，保持coverage0；当前76/76全文覆盖。

待root独审后才能apply；恢复命令使用同脚本restore --source <restore-map.json内exact相对路径>，不得覆盖不同内容，partial/pending/journal保留。9个真实Windows fixture全部通过，原001脚本/plan/回执字节不动。
