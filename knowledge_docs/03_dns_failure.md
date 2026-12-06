# 域名解析失败

## 现象

日志出现 `Name or service not known`、`Temporary failure in name resolution` 或 `UnknownHostException`。

## 可能原因

域名拼写错误、DNS 配置异常、解析服务不可达，或运行环境无法解析内部域名。

## 判断依据

在应用实际运行环境中查询域名，检查解析结果和 DNS 配置；宿主机能解析，不代表容器也能解析。

## 处置建议

修正域名及 DNS 配置，检查解析服务和网络。临时绑定 IP 需考虑地址变化、负载均衡及 TLS 校验影响。

