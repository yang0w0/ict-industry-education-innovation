复现是本地模拟专项，不是完整网关或真实模型压测。
准备包含V3改动及原M8测试的工作树（Go 1.27.4、Python 3），执行：
python reproduce.py <工作树绝对路径>
三个版本先构建，再串行各运行60秒并排空，逐请求证据保留在本目录的新子目录。仅运行一次；重跑应使用全新副本以避免混合窗口。
也可在Linux空目录解出上级core-source.tar.gz及local-test-fixtures.tar.gz再作为工作树。生产源码归档面向Linux，不用于从零构建Windows。
