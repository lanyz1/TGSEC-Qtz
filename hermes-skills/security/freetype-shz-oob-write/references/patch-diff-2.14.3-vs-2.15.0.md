# FreeType Ins_SHZ 补丁差分（2.14.3 → 2.15.0）

修复提交：`1803559c4ee407d0bcbf2a67dbe96690cee869d2`
作者：Alexei Podtelezhnikov
日期：2026-04-22（UTC 04-23）
主题：`* src/truetype/ttinterp.c (Ins_SHZ): Fix the range limit.`
Fixes：#1419、#1420、oss-fuzz 499455833
发布：随 FreeType 2.15.0（2026-10-12）

## 提交补丁（全文）

```diff
@@ -5132,13 +5132,11 @@
     /* XXX: UNDOCUMENTED! SHZ doesn't move the phantom points.     */
     /*      Twilight zone has no real contours, so use `n_points'. */
     /*      Normal zone's `n_points' includes phantoms, so must    */
-    /*      use end of last contour.                               */
+    /*      subtract them.                                         */
     if ( exc->GS.gep2 == 0 )
       limit = exc->zp2.n_points;
-    else if ( exc->GS.gep2 == 1 && exc->zp2.n_contours > 0 )
-      limit = exc->zp2.contours[exc->zp2.n_contours - 1] + 1;
     else
-      limit = 0;
+      limit = exc->zp2.n_points - 4U;
 
     /* XXX: UNDOCUMENTED! SHZ doesn't touch the points */
     for ( i = 0; i < limit; i++ )
```

（2.15.0 实际落地时该函数被整体重写为 `switch(args[0])` 形式，见下。）

## 2.14.3 原函数

```c
Ins_SHZ( TT_ExecContext  exc,
           FT_Long*        args )
  {
    TT_GlyphZoneRec  zp;
    FT_UShort        refp;
    FT_F26Dot6       dx,
                     dy;

    FT_UShort        limit, i;


    if ( BOUNDS( args[0], 2 ) )
    {
      if ( exc->pedantic_hinting )
        exc->error = FT_THROW( Invalid_Reference );
      return;
    }

    if ( Compute_Point_Displacement( exc, &dx, &dy, &zp, &refp ) )
      return;

    /* XXX: UNDOCUMENTED! SHZ doesn't move the phantom points.     */
    /*      Twilight zone has no real contours, so use `n_points'. */
    /*      Normal zone's `n_points' includes phantoms, so must    */
    /*      use end of last contour.                               */
    if ( exc->GS.gep2 == 0 )
      limit = exc->zp2.n_points;
    else if ( exc->GS.gep2 == 1 && exc->zp2.n_contours > 0 )
      limit = exc->zp2.contours[exc->zp2.n_contours - 1] + 1;
    else
      limit = 0;

    /* XXX: UNDOCUMENTED! SHZ doesn't touch the points */
    for ( i = 0; i < limit; i++ )
    {
      if ( zp.cur != exc->zp2.cur || refp != i )
        Move_Zp2_Point( exc, i, dx, dy, FALSE );
    }
  }


  /**************************************************************************
   *
   * SHPIX[]:      SHift points by a PIXel amount
   * Opcode range: 0x38
   * Stack:        f26.6 uint32... -->
   */
  static void
```

## 2.15.0 修复后函数

```c
Ins_SHZ( TT_ExecContext  exc,
           FT_Long*        args )
  {
    FT_Vector*       cur;
    FT_UInt          refp, i, limit;
    FT_F26Dot6       dx, dy;


    /* XXX: UNDOCUMENTED! SHZ doesn't move the phantom points, */
    /*      which must be subtracted.                          */
    switch ( (FT_Int)args[0] )
    {
    case 0:
      cur   = exc->twilight.cur;
      limit = exc->twilight.n_points;
      break;

    case 1:
      cur   = exc->pts.cur;
      limit = exc->pts.n_points > 4U ? exc->pts.n_points - 4U : 0;
      break;

    default:
      if ( exc->pedantic_hinting )
        exc->error = FT_THROW( Invalid_Reference );
      return;
    }

    if ( Compute_Point_Displacement( exc, &dx, &dy, cur, &refp ) )
      return;

    /* XXX: UNDOCUMENTED! SHZ doesn't touch the points. */
    if ( dx )
    {
#ifdef TT_SUPPORT_SUBPIXEL_HINTING_MINIMAL
      /* See `ttinterp.h' for details on backward compatibility mode. */
      if ( !exc->backward_compatibility )
#endif
        for ( i = 0; i < limit; i++ )
        {
          if ( refp != i )
            cur[i].x = ADD_LONG( cur[i].x, dx );
        }
    }

    if ( dy )
    {
#ifdef TT_SUPPORT_SUBPIXEL_HINTING_MINIMAL
      /* See `ttinterp.h' for details on backward compatibility mode. */
      if ( exc->backward_compatibility != 0x7 )
#endif
        for ( i = 0; i < limit; i++ )
        {
          if ( refp != i )
            cur[i].y = ADD_LONG( cur[i].y, dy );
        }
    }
  }


  /**************************************************************************
   *
   * SHPIX[]:      SHift points by a PIXel amount
   * Opcode range: 0x38
   * Stack:        f26.6 uint32... -->
   */
  static void
```

## 语义差异（利用侧要点）

- 2.14.3：`gep2==1` 时 `limit = contours[n_contours-1]+1`。对**嵌套复合字形**，`zp2.cur` 已指向当前组件起点，`contours[]` 却是整字绝对端点 → 索引双重偏移 → `Move_Zp2_Point` 越界。
- 2.15.0：normal zone 固定 `limit = n_points - 4`（排除 phantom），`cur` 直接取 `exc->pts.cur`；不再依赖 `contours[]`。
- 越界宽度：每个 index 一次 `FT_Vector` 读写（8 字节，x/y 各 4）；`dx/dy` 非零时写回坐标。
- phantom 点：normal zone 的 `n_points` 含 4 个 phantom；旧代码用轮廓端点绕开它们，反而在复合场景算错。

## 外部记录

- Project Zero 505355061（2026-06-05 公开）："Heap Buffer Overflow via Improper Limit Calculation in TrueType SHZ Instruction"，确认 2.14.3 与 git head `f2b3f969`，Credit: Mateusz Jurczyk。
- Mozilla bug 2032043：`Heap buffer overflow in FreeType SHZ instruction via nested composite TrueType glyph [@ Move_Zp2_Point]`，S2/sec-high，whiteboard 含 `adv-main150.0.2`；最小复现：glyph 4=composite(1,3)，glyph 3=composite(2)+SHZ，100 点 → start_point=100，limit=110，访问 points[100..209]，分配 160 项 → 49 项越界。
- Mozilla bug 2038537：`FreeType 2.14.3 TT SHZ: 8-byte OOB write per instruction from composite glyph hinting`，`adv-main151.0.3`。
- Firefox 侧 CVE：CVE-2026-10701（"Incorrect boundary conditions in the Graphics: Text component"，151.0.3 修复，CVSS 7.5）。
- oss-security 2026-06-06：Project Zero 同日公开 4 个 FreeType bug，当时均无 CVE；FreeType 2.15.0 的 CHANGES 只点名 CVE-2026-95512（CID loader），未逐条列 SHZ。
