# 所見（MiniMax-H3-Image の te-layer、TE Q8_0 を上限 80G で、RTX PRO 6000 Blackwell Max-Q 96 GiB・RAM 512 GiB、2026-11-18）

[2048² と te-layer の記録](../ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-2048-te-layer-20261118/notes.md)で、
TE Q8_0 の te-layer の 2 組がメモリ上限 48G で止まった。実際のピークを知るため、上限を 80G（MemoryHigh 79G）に上げて、文字からの生成だけを測った（#95）。

## まとめ

- **2 組とも起動した。** ロード時の RAM のピークは、DiT BF16 × TE Q8_0 で 68.8 GiB、DiT Q8_0 × TE Q8_0 で 51.3 GiB。差（17.5 GiB）は、
  DiT の GGUF の大きさの差（17.5 GiB）とほぼ同じ。ロード中は DiT も RAM に載ると見ている（推測）
- 生成中は、どちらも約 30 GiB（DiT の分が無くなる）
- 1 枚は、文字からの生成で 5.4 秒（DiT BF16）と 5.8 秒（DiT Q8_0）
