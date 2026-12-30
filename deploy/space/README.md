---
title: Sanad
sdk: gradio
sdk_version: 6.34.0
python_version: "3.12.12"
app_file: serve.py
pinned: false
short_description: Search the hadith, the most authentic first
preload_from_hub:
  - Snowflake/snowflake-arctic-embed-m-v2.0 onnx/model_int8.onnx,tokenizer.json
  - Xenova/bge-m3 onnx/model_int8.onnx,tokenizer.json
  - cross-encoder/ms-marco-MiniLM-L6-v2 onnx/model_quint8_avx2.onnx,tokenizer.json,config.json,model.safetensors
  - cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 onnx/model_quint8_avx2.onnx,tokenizer.json,config.json,model.safetensors
---

The search engine behind Sanad. It is not for commercial use. The texts belong to those who
gave them and are not in this repository. The page "How it works" names every source.
