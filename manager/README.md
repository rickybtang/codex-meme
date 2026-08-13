# Codex Meme Library Manager

这是 Codex Meme 的可选本地图库模块。Hook 可以单独使用；管理器不要求把私人图片提交到仓库，图库目录通过 `--library` 指定。

## 启动管理页面

```bash
python manager/server.py --library /path/to/meme-library
```

服务只监听 `127.0.0.1`。页面支持导入、批量选择、可恢复批量删除、人工纠错，以及按主体、情绪、动作、场景、语气和格式筛选。每个筛选项会列出本地清单中已有的全部值。

“触发控制台”可以统一管理全局开关、默认概率、预热、冷却，以及每个工作场景的启用状态、概率、冷却、优先级、识别关键词、排除词和候选图片标签。用户可以新增空白场景、复制任意场景作为模板、自定义显示名称/说明/排序，并删除非 `default` 场景；`default` 始终保留为兜底。保存时会先将旧配置复制到 Hook 目录下的 `config-backups`，页面会显示准确回滚文件；新配置从下一轮对话开始生效。服务只允许更新这些公开字段，`asset_roots`、日志开关等内部参数会原样保留。

控制台会读取仓库 `presets/` 下的场景预设。加载预设只修改页面草稿，仍需点击“保存全部配置”才会写入实际 Hook 配置。

## ChineseBQB 数据源

启动时增加 `--source /path/to/ChineseBQB` 即可接入本地 ChineseBQB。页面搜索读取本地 Git 索引，不需要网络；结果每批加载 60 张，接近页面底部时自动加载下一批。图片预览保存到图库同级的 `codex-meme-library.source-preview-cache`，只有勾选并批量导入后才进入正式图库和视觉标注队列。

对于 partial clone 中尚未缓存的 blob，第一次预览需要 Git 网络，失败时页面提供重试。单次最多导入 200 张；搜索和已缓存预览仍可离线使用。

## AI 视觉标注

文件名推断只是新图片的临时引导，状态为 `inferred`，不能冒充视觉识别。可信的视觉标注流程分为两步：

```bash
python manager/tagging.py --library /path/to/meme-library queue --limit 30
python manager/tagging.py --library /path/to/meme-library apply /path/to/results.json
```

`queue` 输出待识别图片的绝对路径；Codex 读取图片本身后生成结果。`apply` 默认信任视觉识别结果，自动写入清单，并记录 `status=tagged`、`source=ai-vision`、置信度和时间，不设置人工确认关卡。识别不准时再从管理页面修正，状态会记录为 `corrected/manual`。

结果文件是 JSON 数组；每项包含 `id`、可选的 `label` 和 `confidence`，以及 `tags` 下的 `subject`、`emotion`、`action`、`scene`、`tone`、`format` 数组。

当前方案复用 Codex 对话中的视觉能力，不需要额外 API Key，也不会按每次 Hook 触发重复识图。图片只识别一次，之后 Hook 直接按已落盘标签筛选。

安装项目内的 `skills/codex-meme-tag` 后，可以用 `$codex-meme-tag all` 完成全部待标注图片、`$codex-meme-tag next 30` 处理下一批，或 `$codex-meme-tag status` 查看进度。“清空待标注队列”在该 Skill 中表示完成全部视觉标注，绝不删除图片。
