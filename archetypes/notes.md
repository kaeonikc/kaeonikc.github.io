---
title: "{{ replace .File.ContentBaseName "-" " " | title }}"
slug: "{{ .File.ContentBaseName }}"
date: {{ .Date }}
topic: ""
tags: []
summary: ""
math: true
draft: true
source: own          # gemini | ai-mode | own
ai_assisted: false
verified:            # YYYY-MM-DD, required when ai_assisted is true
comments: true
---
