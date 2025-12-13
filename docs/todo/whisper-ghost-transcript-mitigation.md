---
title: "Whisper Ghost Transcript 幻覺問題緩解方案"
description: "研究並實作 Whisper 語音轉文字的幻覺問題解決方案"
last_modified: "2025-12-14 01:40"
status: pending
---

# Whisper Ghost Transcript 幻覺問題緩解方案

## 問題描述

Whisper 在處理音訊時會產生「幻覺文字」(Ghost Transcript)，特別是在靜音段落。

### 常見幻覺內容
- "Thank you for watching" / "謝謝觀看"
- "Subscribe to my channel" / "請訂閱"
- "Subtitles by Amara.org"
- Gmail 相關的莫名文字

### 發生原因
- Whisper 訓練資料包含大量 YouTube 影片字幕
- 模型「學會」這些常見結尾並在靜音時產生
- 約 1% 的轉錄會包含完整的幻覺句子
- 超過 30 秒的音訊更容易觸發

---

# 待辦事項

## 1. 參數調整方案

- [ ] 測試 `condition_on_previous_text=False` 效果
- [ ] 調整 `no_speech_threshold` (建議 0.1-0.2)
- [ ] 設定 `temperature=0` 確保確定性解碼
- [ ] 測試 `beam_size=5` 配置

## 2. Prompt 引導方案

- [ ] 測試 `initial_prompt` 參數效果
- [ ] 建立適合的 prompt 範本：
  ```
  "This is a voice recording. Do not add any phrases like 'thank you for watching',
  'subscribe', or any YouTube-style endings. Only transcribe the actual spoken content."
  ```
- [ ] 測試中文專用 prompt：
  ```
  "這是語音錄音。只轉錄實際說出的內容，不要添加任何未說出的文字。"
  ```

## 3. 預處理方案 (VAD)

- [ ] 評估 Silero-VAD 整合
- [ ] 評估 webrtcVAD 整合
- [ ] 實作靜音段落切除功能
- [ ] 測試預處理對幻覺的減少效果

## 4. 後處理過濾方案

- [ ] 建立幻覺黑名單
  ```python
  HALLUCINATION_BLACKLIST = [
      "thank you for watching",
      "謝謝觀看",
      "thanks for watching",
      "subscribe to my channel",
      "subtitles by",
      "請訂閱",
      "感謝收看"
  ]
  ```
- [ ] 實作後處理過濾函數
- [ ] 考慮使用 Aho-Corasick 演算法提升效能

## 5. 綜合測試

- [ ] 準備測試音訊（含靜音段落）
- [ ] 比較各方案效果
- [ ] 記錄最佳配置組合

---

# 技術方案參考

## 推薦參數配置

```python
transcribe_options = {
    "condition_on_previous_text": False,
    "no_speech_threshold": 0.1,
    "temperature": 0,
    "beam_size": 5,
    "initial_prompt": "Transcribe only the actual spoken words. Do not add any phrases like 'thank you for watching' or 'subscribe'."
}
```

## 後處理過濾範例

```python
HALLUCINATION_BLACKLIST = [
    "thank you for watching",
    "謝謝觀看",
    "thanks for watching",
    "subscribe to my channel",
    "subtitles by",
    "請訂閱"
]

def filter_hallucinations(text):
    text_lower = text.lower()
    for phrase in HALLUCINATION_BLACKLIST:
        if phrase.lower() in text_lower:
            # 使用正則表達式移除（保留大小寫不敏感）
            import re
            text = re.sub(re.escape(phrase), "", text, flags=re.IGNORECASE)
    return text.strip()
```

## 效果評估

| 方法 | 效果 | 複雜度 | 說明 |
|------|------|--------|------|
| VAD 預處理 | ⭐⭐⭐ | 中 | 切除靜音段落，根本解決 |
| 後處理過濾 | ⭐⭐⭐ | 低 | 簡單有效，但可能漏網 |
| `condition_on_previous_text=False` | ⭐⭐ | 低 | 防止幻覺傳播 |
| `no_speech_threshold` 調高 | ⭐⭐ | 低 | 過濾靜音段落 |
| `initial_prompt` | ⭐ | 低 | 有幫助但不可靠 |

---

# 參考資料

## GitHub Discussions
- [A possible solution to Whisper hallucination - Discussion #679](https://github.com/openai/whisper/discussions/679)
- [Share your hallucinations here - Discussion #1873](https://github.com/openai/whisper/discussions/1873)
- [Hallucination on audio with no speech - Discussion #1606](https://github.com/openai/whisper/discussions/1606)
- [a Hallucination issue with large-v3 model - Discussion #2280](https://github.com/openai/whisper/discussions/2280)

## OpenAI Community
- [How to avoid Hallucinations in Whisper transcriptions?](https://community.openai.com/t/how-to-avoid-hallucinations-in-whisper-transcriptions/125300)
- [Whisper hallucination - how to recognize and solve?](https://community.openai.com/t/whisper-hallucination-how-to-recognize-and-solve/218307)

## 學術研究
- [Careless Whisper: Speech-to-Text Hallucination Harms (ACM FAccT 2024)](https://dl.acm.org/doi/10.1145/3630106.3658996)
- [Investigation of Whisper ASR Hallucinations Induced by Non-Speech Audio (arXiv 2501.11378)](https://arxiv.org/html/2501.11378v1)

## 新聞報導
- [OpenAI's Whisper transcription tool has hallucination issues - TechCrunch](https://techcrunch.com/2024/10/26/openais-whisper-transcription-tool-has-hallucination-issues-researchers-say/)
- [AI transcription tools 'hallucinate,' too - Science](https://www.science.org/content/article/ai-transcription-tools-hallucinate-too)
- [OpenAI's transcription tool Whisper makes up words patients have never said - Healthcare Brew](https://www.healthcare-brew.com/stories/2024/11/18/openai-transcription-tool-whisper-hallucinations)

## 相關工具
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) - 支援 VAD 整合
- [Silero-VAD](https://github.com/snakers4/silero-vad) - Voice Activity Detection
- [whisper.cpp](https://github.com/ggerganov/whisper.cpp) - C++ 實作版本

---

# 備註

- Prompt 方案無法 100% 阻止幻覺，建議採用多層防護
- OpenAI 已在 2023 年底更新模型以減少幻覺，但問題仍存在
- 醫療等高風險場景不建議直接使用 Whisper 而不經人工審核
