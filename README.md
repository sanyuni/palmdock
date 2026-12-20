# 掌舱 PalmDock

把闲置 Android 手机变成一台随身 Linux 开发主机。保留 Android，使用 Termux + PRoot-Distro 运行 Ubuntu 24.04 ARM64 用户空间。手机独立托管 HTTPS 管理面板，电脑只需浏览器。

[项目仓库](https://github.com/sanyuni/palmdock) · [Termux](https://github.com/termux/termux-app#installation) · [Termux:Boot](https://github.com/termux/termux-boot) · [PRoot-Distro](https://github.com/termux/proot-distro)

## 实测范围

开发机为荣耀 V30 Pro，使用 proot-distro 5.11.0、Ubuntu 24.04、Python 与 Tornado。实机逐步部署并验证过面板、软件安装、文件恢复、两种 GNOME 会话、Nginx、Node.js、Python、进程重启、定时脚本、MariaDB 和 Redis。下面的全新安装脚本由这些步骤整理而来，尚未在另一台空白手机完整跑通。不同设备的后台策略、GPU 和传感器权限会影响结果。

这是个人开发工具。PRoot 与 Android 共用内核，不能当作强隔离环境。不要在其中运行陌生代码。不要将面板或终端映射到公网。面板账号能操作 Ubuntu root 环境，不能据此获得 Android root 权限。

## 1　准备手机

- 使用 ARM64 手机，建议预留至少 10 GiB，装桌面时多留空间。手机与电脑连入同一可信 Wi-Fi，避开访客隔离网络。
- 从同一发行渠道安装 Termux 和可选的 Termux:Boot，分别启动一次。允许后台运行，按机型调整电池优化和自启动。基础部署无需 USB 调试、代理订阅或刷机。
- 在手机 Wi-Fi 详情中找手机 IPv4，在 Windows 上运行 `ipconfig` 找 Wi-Fi 适配器的 IPv4。建议在路由器固定两台设备的地址。
- 在手机 Termux 中执行以下命令。示例中手机是 `192.168.1.50`，电脑是 `192.168.1.60`，请换成自己的两个地址并保持顺序。

```bash
pkg update
pkg install -y git
cd ~
git clone https://github.com/sanyuni/palmdock.git PalmDock
cd PalmDock
bash install.sh 192.168.1.50 192.168.1.60
```

若拿到的是安装 ZIP，将它放在手机 Download，先执行 `termux-setup-storage` 并授予权限，再执行 `pkg install unzip` 和 `unzip ~/storage/downloads/PalmDock-Setup.zip -d ~`，进入 ~/PalmDock 运行同一安装命令。不要直接在共享存储执行脚本。

脚本针对全新 Termux 环境，会检查同名 Ubuntu 和面板目录。已有数据时先单独备份，不要删除保护标记来强制安装。依赖通过 Termux、Ubuntu、PyPI 和 npm 下载。Nginx 和两种数据库使用 Ubuntu 软件包解压到 /opt 独立目录，不接管系统服务。网络中断可在原目录用原地址重试。若 apt 提示上次配置未完成，先处理提示再重试。

## 2　第一次登录

安装结束后在 Termux 查看初始密码和证书指纹，仅在自己的屏幕上操作。

```bash
cat ~/mini-host/private/password
openssl x509 -in ~/mini-host/private/server.pem -noout -fingerprint -sha256
```

手机打开 https://127.0.0.1:8765/ ，电脑打开 https://192.168.1.50:8765/ 并替换地址。遇到自签名证书提示时，核对 SHA-256 指纹一致后再继续。账号为 `admin`。登录后在系统设置修改密码。每台手机均独立生成凭据。证书有效期 365 天。登录闲置 30 分钟过期。

启动、停止与排查均在 Termux 操作。

```bash
~/start-panel
tail -n 20 ~/mini-host/private/runtime.log
tail -n 20 ~/mini-host/private/panel.log
# 维护时才执行，会中断 Web 终端和托管实例
~/stop-panel
```

Termux:Boot 使用 ~/.termux/boot/20-minipanel。启动后先解锁手机并检查面板。开机脚本的存在不能保证厂商允许后台进程常驻。

## 3　十分钟验收

1. 总览每 5 秒采样，CPU 按 Termux 相关进程占整机核心总算力估算。温度、充电状态无法读取时显示不可用。内存、温度、磁盘及软件任务异常时会在页面提示。阈值只是提醒。
2. Web 终端运行 `cat /etc/os-release`、`uname -m`、`htop --version`。应用商店可查 Ubuntu 软件包、预览依赖并安装。只允许卸载面板安装且不会牵连其他软件的包。
3. 网站管理 → 静态网站，填 `hello` 和 `18080`，目录留空。默认在手机打开 http://127.0.0.1:18080/ 。若勾选 Wi-Fi，使用手机的 Wi-Fi 地址访问，Nginx 只放行配置的设备。在文件管理中编辑 hello/index.html，刷新站点验证。HTTP 站点没有面板登录保护，不放敏感内容。
4. 应用中心部署 Node.js 接口 `demo-api`，选端口 18081。网站管理新建反向代理 `demo-web`，端口 18082，选择 demo-api，访问后应得到 JSON。Python 模板使用 SQLite 记录访问次数。反向代理只支持托管应用的本机 HTTP 端口。删除应用前先移除引用它的代理。
5. 进程守护中查看日志、重启和停止。自定义脚本放在 /root/projects 下的独立目录，支持 .py、.js 和 .sh。只填文件名，不填整条命令。程序要以前台方式运行，自己监听 127.0.0.1 和环境变量 PORT。面板只跟踪进程，运行中不代表应用已通过 HTTP 检查。连续失败五次会暂停。主动停止后不会自动拉起。移除实例保留项目文件。
6. 创建定时任务时立即执行一次，以后按分钟间隔执行，上一轮未结束时不并发。适合执行短脚本。进程守护与定时任务均依赖面板存活。
7. 数据库页添加 Redis 或 MariaDB，使用页面给出的命令在 Ubuntu 终端连接。Redis 输入 `PING`，MariaDB 输入 `SELECT VERSION();`。两者只开放本机 Unix 套接字，同一 Termux 环境内的进程可能访问，不能用来托管不可信租户。PostgreSQL 在测试机共享内存初始化阶段阻塞，此版未提供。
8. 文件管理仅操作 /root/projects，上传上限 32 MiB，UTF-8 编辑上限 64 KiB。备份恢复支持手动、每天或每周生成 ZIP，未压缩总量不超过 2 GiB，跳过符号链接。恢复写入新的 restored- 目录。先停止会写入项目的实例，再备份并下载到其他设备。快照不会自动删除。MariaDB、Redis、系统、证书及面板配置不在项目 ZIP 内，需另外备份。

## 4　可选桌面

```bash
cd ~/PalmDock
bash desktop.sh
# 需要实验性 GPU 支持时改用以下命令
bash desktop.sh gpu
```

在面板远程桌面页先启动 CPU 会话。另一个 GPU 会话依赖 VirGL 和驱动支持，能连接桌面不代表所有绘图均由 GPU 完成。卡顿或黑屏时先退回 CPU。TigerVNC 和 noVNC 只在本机监听，通过 HTTPS 面板连接。不要公开 VNC 密码或端口。停止桌面前先保存工作。

## 5　可选 SSH

默认使用面板的 Web 终端即可。需要独立 SSH 时，在电脑生成一对新的 Ed25519 密钥，仅将公钥文件复制到手机 Termux 的 ~/palmdock.pub。不要传私钥。

```bash
# 电脑
ssh-keygen -t ed25519 -f palmdock_key
ssh-keygen -lf palmdock_key.pub
# 手机（已授权共享存储时）
cp ~/storage/downloads/palmdock_key.pub ~/palmdock.pub
cd ~/PalmDock
bash ssh.sh
```

确认公钥指纹后输入 YES。使用脚本输出的 Termux 用户名及主机指纹。USB 通道需要电脑安装 ADB 并授权手机，执行 `adb forward tcp:18022 tcp:8022`，再执行 `ssh -i palmdock_key -p 18022 用户名@127.0.0.1`。Wi-Fi 通道按需在服务管理启动，使用手机 IP 和端口 8023，仅接受密钥，SSH 监听范围独立于面板白名单。进入后执行 `proot-distro login ubuntu`。重启手机后按需重新运行 ~/start-usb。

## 6　排错和维护

- 连接被拒绝先检查手机本机入口，再核对 Wi-Fi、后台权限、电脑源地址和服务状态。其他电脑默认禁止访问。手机或电脑地址改变时优先恢复原 DHCP 租约，地址写入 host.py、server.py、workloads.py 和证书。不要直接放开白名单。
- 数据库、Nginx 与面板依赖采用独立目录，系统升级不会自动更新这些程序。升级时先备份并单独检查版本和兼容性。
- 代码在 ~/mini-host，运行数据在 ~/mini-host/private，实例定义在 workloads.json。目录名和部分脚本沿用早期命名。仅分享原始仓库，不分享安装后的配置、日志、密钥、订阅、个人备份和调试截图。
- 本项目不依赖 Windows 后台服务。面板停止会结束托管进程，Android 强杀或重启可能中断任务。重要服务应另做备份和恢复演练。

