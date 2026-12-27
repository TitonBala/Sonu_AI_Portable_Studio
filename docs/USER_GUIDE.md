# User guide

1. Build or receive the `Sonu-AI-Portable-Studio` folder. Keep it together; do not move `SonuAI.exe` out of it.
2. Copy your model file (for example `Qwen3.5-9B-Q4_K_M.gguf`) into `Models\GGUF\`. No model is included.
3. Double-click `SonuAI.exe`. The model selection screen lists what it found.
4. Select a model and press **Start Model**. Loading is not implemented yet in this build; the app says so and does not substitute another model.

Data (config, logs, projects) is stored only inside this folder.

## Limitations (current build)
- Model loading, chat, the coding agent, terminal, and build/test runners are NOT implemented yet.
- GPU (Vulkan / RX 580) acceleration is not verified.
- Qwen3.5 has not been run on any real file.
