# logrot-cli

Size-based nginx access log rotation for small servers. Files that reach `--max-bytes` are gzipped to `access.log.N.gz`, and older archives are pruned to `--keep`.

Defaults are 10 MiB and 7 archives; pass `--dry-run` to inspect what would rotate.

```bash
python -m src.logrot --dir /var/log/nginx --max-bytes 10485760 --keep 7
```

Source: https://github.com/carroll32/logrot-cli
