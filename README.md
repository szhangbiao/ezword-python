# ezword-python

主要用于采集 Ezword 的单词来源并入库

## 本地配置

首次克隆或换机器后，复制配置模板并填入真实值（`.env` 已被 `.gitignore` 忽略，不会提交）：

```bash
cp .env.example .env        # macOS / Linux / Git Bash
copy .env.example .env      # Windows CMD / PowerShell
```

`INGEST_API_URL` / `INGEST_API_KEY` 由 `src/config.py` 按 **进程环境变量 > `.env` > 默认值** 的优先级读取；离线生成 JSON（`--target json`）无需配置，仅 `--target api` 需要凭证。

## 词库源

[Dict](https://github.com/kajweb/dict)
[Dictionary](https://github.com/mahavivo/english-dictionary)
[Mor](https://github.com/Zhangtd/MorTransformation)
[词库 103976](https://github.com/1eez/103976)
[en2zh](https://github.com/heng1025/en2zh)
[ECDICT](https://github.com/skywind3000/ECDICT)
[DictionaryData](https://github.com/LinXueyuanStdio/DictionaryData)

### 单词发音

有道发音接口：

```bash
#type 1 为英音 2 为美音，word支持多个单词
https://dict.youdao.com/dictvoice?audio={word}&type={1|2}
```

### 产品方向

-   儿童英语
-   成人英语

### 竞品参考

-   [句乐部](https://julebu.co/) - [Github](https://github.com/cuixueshe/earthworm)
-   [ez 背单词](https://ezbdc.dashu.ai/)
-   [可可背单词](http://word.kekenet.com/)
-   [扇贝](https://web.shanbay.com/web/main/index)
-   [typing-word](https://typewords.cc/) - [Github](https://github.com/zyronon/typing-word)
-   [Qwerty Learner](https://qwerty.kaiyi.cool/) - [Github](https://github.com/RealKai42/qwerty-learner/)
-   [WordPecker](https://github.com/baturyilmaz/wordpecker-app)
-   [DictionaryByGPT4](https://github.com/Ceelog/DictionaryByGPT4) 
-   [NCE-Flow](https://github.com/luzhenhua/NCE-Flow)
-   [NCE](https://github.com/iChochy/NCE)
-   [速声英语](https://ss.aihu.cn/) 
-   [词光](https://0xlei.tech/words) - [word-atlas](https://github.com/designfuchen/word-atlas)

### 产品形态

-   微信小程序
-   Web 网页
-   Buddy 应用
-   Chrome 插件

### 技术选型

-   建站模版
-   Next.js + TypeScript
-   宣发[HtmlToVideo](https://github.com/wx4766/html-to-video)
