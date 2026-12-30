# Burst service times

[Findings](README.md) · [Methods](PROTOCOL.md) · [Raw primary histograms](measurements.zip) · [Update experiment](lookahead.zip)

Each percentile is the median of three session medians of four process percentiles, in **ns per call**. The maximum is the worst individual burst. Plain is the median whole-pass cost **per input frame** in ns. Clock cost stays in every instrumented result. Directly dividing displayed medians can give a different ratio.

## Primary comparisons and replications

Fused p99 divided by itch-book on dense activity or Run + SSSE3 on sparse activity, 64 frames per call. Clang with wide keys is primary. Each session pairs four processes in log space. The final ratio is the median of those three ratios. [Rules](PROTOCOL.md).

| Compiler | Keys | Selected | Control | A | B | C | Median | Lower | Tied | Result |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| clang | wide | 100% | itch-book | 0.8921× | 1.0159× | 0.9306× | 0.9306× | 8/12 | 0 | Miss |
| clang | wide | 2.62% | Run + SSSE3 | 0.9497× | 0.9746× | 1.0476× | 0.9746× | 6/12 | 0 | Pass |
| clang | hot | 100% | itch-book | 0.9583× | 1.0100× | 0.9689× | 0.9689× | 6/12 | 2 | Miss |
| clang | hot | 2.62% | Run + SSSE3 | 0.9583× | 1.0225× | 0.9583× | 0.9583× | 6/12 | 1 | Pass |
| gcc | wide | 100% | itch-book | 1.0948× | 0.9256× | 1.1808× | 1.0948× | 5/12 | 0 | Miss |
| gcc | wide | 2.62% | Run + SSSE3 | 0.8995× | 1.1279× | 0.9058× | 0.9058× | 6/12 | 1 | Miss |
| gcc | hot | 100% | itch-book | 0.7615× | 0.7290× | 0.7506× | 0.7506× | 12/12 | 0 | Pass |
| gcc | hot | 2.62% | Run + SSSE3 | 0.8483× | 0.8861× | 0.8704× | 0.8704× | 11/12 | 0 | Pass |

## Clang · fold

| Input | Frames | Path | p50 | p90 | p99 | p99.9 | Max | Plain |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| dense-hot | 64 | Shipped switch | 766.4 | 831.3 | 1,131.9 | 41,724.2 | 2,183,003.8 | 13.495 |
| dense-hot | 64 | itch-book | 430.7 | 470.8 | 621.0 | 20,979.7 | 8,062,300.1 | 7.235 |
| dense-hot | 64 | Run + SSSE3 | 541.0 | 581.0 | 861.4 | 31,076.9 | 3,024,308.3 | 9.143 |
| dense-hot | 64 | Fused | 290.5 | 310.5 | 515.9 | 8,676.2 | 2,110,965.0 | 4.791 |
| dense-wide | 64 | Shipped switch | 771.3 | 831.4 | 1,116.8 | 33,654.6 | 11,502,043.9 | 13.321 |
| dense-wide | 64 | itch-book | 430.7 | 470.8 | 611.1 | 17,958.9 | 2,073,585.6 | 6.952 |
| dense-wide | 64 | Run + SSSE3 | 546.0 | 586.0 | 841.4 | 19,626.1 | 3,730,538.0 | 8.930 |
| dense-wide | 64 | Fused | 290.5 | 310.5 | 485.8 | 2,609.5 | 6,962,692.9 | 4.753 |
| mixed-hot | 64 | Shipped switch | 771.4 | 821.5 | 1,026.8 | 37,140.4 | 8,825,810.2 | 13.151 |
| mixed-hot | 64 | itch-book | 460.8 | 505.8 | 586.0 | 21,045.2 | 3,540,264.2 | 7.648 |
| mixed-hot | 64 | Run + SSSE3 | 545.9 | 601.0 | 766.3 | 24,225.9 | 2,271,523.9 | 9.171 |
| mixed-hot | 64 | Fused | 420.8 | 470.8 | 581.0 | 21,694.0 | 8,689,000.6 | 7.034 |
| mixed-wide | 64 | Shipped switch | 776.3 | 831.4 | 1,001.8 | 33,921.4 | 3,922,951.8 | 13.065 |
| mixed-wide | 64 | itch-book | 460.8 | 505.8 | 576.0 | 18,454.5 | 3,048,119.7 | 7.503 |
| mixed-wide | 64 | Run + SSSE3 | 550.9 | 601.0 | 761.3 | 26,699.9 | 15,090,339.2 | 9.372 |
| mixed-wide | 64 | Fused | 420.8 | 465.8 | 576.0 | 20,905.5 | 2,745,442.2 | 7.033 |
| sparse-hot | 64 | Shipped switch | 530.9 | 571.0 | 641.1 | 20,959.3 | 2,352,852.2 | 8.586 |
| sparse-hot | 64 | itch-book | 240.4 | 260.4 | 295.5 | 1,803.0 | 2,874,292.3 | 3.746 |
| sparse-hot | 64 | Run + SSSE3 | 185.3 | 210.3 | 250.4 | 686.1 | 2,868,138.2 | 2.675 |
| sparse-hot | 64 | Fused | 170.3 | 195.3 | 235.4 | 671.1 | 7,499,009.3 | 2.566 |
| sparse-wide | 64 | Shipped switch | 530.9 | 570.9 | 686.1 | 44,527.6 | 8,759,910.3 | 9.119 |
| sparse-wide | 64 | itch-book | 240.5 | 260.4 | 295.5 | 681.2 | 42,441,079.9 | 3.649 |
| sparse-wide | 64 | Run + SSSE3 | 185.3 | 210.3 | 250.4 | 1,487.4 | 1,487,954.6 | 2.756 |
| sparse-wide | 64 | Fused | 170.3 | 195.4 | 230.4 | 576.0 | 2,308,131.3 | 2.543 |

## Clang · activity

| Input | Frames | Path | p50 | p90 | p99 | p99.9 | Max | Plain |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| dense-hot | 16 | Shipped switch | 150.2 | 170.3 | 190.3 | 510.9 | 2,905,531.4 | 8.510 |
| dense-hot | 16 | itch-book | 130.2 | 140.2 | 160.3 | 380.6 | 2,478,866.2 | 7.120 |
| dense-hot | 16 | Run + SSSE3 | 120.2 | 130.2 | 155.2 | 425.7 | 3,055,565.2 | 6.662 |
| dense-hot | 16 | Fused | 125.2 | 145.2 | 170.3 | 515.8 | 3,129,363.2 | 7.360 |
| dense-hot | 64 | Shipped switch | 480.8 | 530.8 | 656.1 | 21,282.5 | 2,089,102.6 | 7.832 |
| dense-hot | 64 | itch-book | 390.6 | 415.7 | 495.8 | 10,441.9 | 2,054,261.2 | 6.048 |
| dense-hot | 64 | Run + SSSE3 | 345.6 | 380.6 | 455.7 | 2,879.7 | 2,749,041.1 | 5.532 |
| dense-hot | 64 | Fused | 350.6 | 390.7 | 490.8 | 7,512.5 | 12,108,194.7 | 5.661 |
| dense-hot | 256 | Shipped switch | 1,748.0 | 1,868.1 | 2,654.3 | 67,038.8 | 2,311,668.8 | 7.456 |
| dense-hot | 256 | itch-book | 1,407.3 | 1,477.5 | 1,918.8 | 60,456.9 | 2,518,255.2 | 5.905 |
| dense-hot | 256 | Run + SSSE3 | 1,242.5 | 1,332.7 | 1,667.6 | 55,082.7 | 7,479,262.7 | 5.242 |
| dense-hot | 256 | Fused | 1,252.2 | 1,342.4 | 1,883.4 | 52,361.1 | 1,902,265.8 | 5.327 |
| dense-wide | 16 | Shipped switch | 405.7 | 651.1 | 931.5 | 21,489.8 | 11,682,493.7 | 31.170 |
| dense-wide | 16 | itch-book | 390.6 | 606.0 | 846.4 | 12,957.2 | 22,803,824.2 | 28.809 |
| dense-wide | 16 | Run + SSSE3 | 355.6 | 525.9 | 716.2 | 2,824.6 | 3,079,275.2 | 24.038 |
| dense-wide | 16 | Fused | 440.7 | 646.1 | 926.6 | 23,308.2 | 7,097,625.7 | 32.295 |
| dense-wide | 64 | Shipped switch | 1,487.4 | 2,163.5 | 3,570.7 | 60,121.3 | 4,473,364.4 | 27.107 |
| dense-wide | 64 | itch-book | 1,332.2 | 1,843.1 | 2,789.4 | 47,279.4 | 10,729,574.8 | 23.768 |
| dense-wide | 64 | Run + SSSE3 | 1,041.7 | 1,482.4 | 2,203.6 | 43,773.4 | 6,813,069.9 | 19.293 |
| dense-wide | 64 | Fused | 1,287.1 | 1,832.9 | 2,804.5 | 58,880.8 | 4,133,011.7 | 23.373 |
| dense-wide | 256 | Shipped switch | 5,970.2 | 8,634.7 | 31,284.0 | 148,174.1 | 7,469,820.3 | 27.711 |
| dense-wide | 256 | itch-book | 4,597.8 | 6,845.9 | 27,952.1 | 125,831.7 | 7,075,901.2 | 20.639 |
| dense-wide | 256 | Run + SSSE3 | 3,555.7 | 5,353.6 | 9,445.0 | 90,064.9 | 3,850,192.2 | 16.253 |
| dense-wide | 256 | Fused | 4,938.2 | 7,067.7 | 28,230.7 | 158,907.5 | 9,064,266.6 | 23.107 |
| mixed-hot | 64 | Shipped switch | 611.0 | 646.1 | 731.2 | 19,518.0 | 2,883,483.7 | 10.013 |
| mixed-hot | 64 | itch-book | 430.7 | 460.8 | 510.8 | 10,808.0 | 2,378,201.4 | 7.130 |
| mixed-hot | 64 | Run + SSSE3 | 430.7 | 470.8 | 540.9 | 18,586.9 | 2,436,187.3 | 6.960 |
| mixed-hot | 64 | Fused | 460.8 | 510.9 | 586.0 | 20,247.3 | 2,250,306.7 | 7.420 |
| mixed-wide | 64 | Shipped switch | 1,227.0 | 1,682.8 | 2,569.4 | 57,714.6 | 3,756,410.8 | 22.024 |
| mixed-wide | 64 | itch-book | 946.6 | 1,337.3 | 1,953.0 | 53,163.9 | 3,534,745.0 | 17.474 |
| mixed-wide | 64 | Run + SSSE3 | 1,076.8 | 1,432.4 | 2,203.7 | 64,853.2 | 9,091,576.1 | 19.620 |
| mixed-wide | 64 | Fused | 1,066.8 | 1,412.4 | 2,143.6 | 49,970.1 | 2,305,008.1 | 19.572 |
| sparse-hot | 64 | Shipped switch | 530.9 | 560.9 | 641.0 | 21,834.9 | 8,227,269.9 | 8.781 |
| sparse-hot | 64 | itch-book | 220.4 | 235.4 | 290.5 | 4,627.6 | 7,685,208.4 | 3.451 |
| sparse-hot | 64 | Run + SSSE3 | 170.3 | 190.3 | 240.4 | 1,482.5 | 8,198,963.8 | 2.544 |
| sparse-hot | 64 | Fused | 170.3 | 190.3 | 235.4 | 611.1 | 2,127,764.3 | 2.449 |
| sparse-wide | 64 | Shipped switch | 565.9 | 791.3 | 1,121.8 | 31,731.4 | 6,072,801.4 | 10.120 |
| sparse-wide | 64 | itch-book | 230.4 | 380.6 | 696.2 | 15,286.4 | 2,499,192.0 | 4.055 |
| sparse-wide | 64 | Run + SSSE3 | 180.3 | 265.4 | 465.8 | 1,647.7 | 2,052,618.7 | 2.905 |
| sparse-wide | 64 | Fused | 180.3 | 280.5 | 530.9 | 2,288.8 | 3,346,013.9 | 3.042 |

## GCC · fold

| Input | Frames | Path | p50 | p90 | p99 | p99.9 | Max | Plain |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| dense-hot | 64 | Shipped switch | 460.8 | 515.8 | 686.1 | 35,673.8 | 8,988,202.0 | 7.986 |
| dense-hot | 64 | itch-book | 510.8 | 540.9 | 706.2 | 43,120.7 | 7,373,913.6 | 8.778 |
| dense-hot | 64 | Run + SSSE3 | 450.8 | 505.8 | 636.3 | 19,340.5 | 16,447,054.8 | 7.753 |
| dense-hot | 64 | Fused | 370.7 | 405.7 | 585.9 | 21,364.2 | 4,090,353.6 | 6.270 |
| dense-wide | 64 | Shipped switch | 465.8 | 510.9 | 661.2 | 18,848.5 | 2,228,658.1 | 7.533 |
| dense-wide | 64 | itch-book | 515.9 | 535.9 | 666.1 | 22,170.8 | 1,732,905.9 | 8.535 |
| dense-wide | 64 | Run + SSSE3 | 445.8 | 500.9 | 631.0 | 22,212.7 | 3,629,617.5 | 7.421 |
| dense-wide | 64 | Fused | 370.6 | 405.7 | 550.9 | 16,347.9 | 6,081,631.3 | 6.033 |
| mixed-hot | 64 | Shipped switch | 616.0 | 656.1 | 816.3 | 38,048.3 | 2,451,372.8 | 10.559 |
| mixed-hot | 64 | itch-book | 440.7 | 480.9 | 540.9 | 15,916.5 | 3,358,800.6 | 7.072 |
| mixed-hot | 64 | Run + SSSE3 | 480.9 | 530.8 | 621.1 | 24,134.7 | 3,452,696.2 | 7.929 |
| mixed-hot | 64 | Fused | 455.8 | 505.8 | 586.0 | 17,113.5 | 2,334,767.6 | 7.329 |
| mixed-wide | 64 | Shipped switch | 611.0 | 646.1 | 791.3 | 38,491.1 | 6,204,672.3 | 10.161 |
| mixed-wide | 64 | itch-book | 440.7 | 485.8 | 596.0 | 30,614.4 | 7,678,223.5 | 7.282 |
| mixed-wide | 64 | Run + SSSE3 | 490.8 | 540.9 | 641.0 | 24,795.3 | 4,471,782.8 | 8.416 |
| mixed-wide | 64 | Fused | 460.7 | 506.0 | 601.0 | 21,404.4 | 2,541,232.2 | 7.732 |
| sparse-hot | 64 | Shipped switch | 576.0 | 621.0 | 691.1 | 22,793.8 | 5,498,750.1 | 9.703 |
| sparse-hot | 64 | itch-book | 210.3 | 220.4 | 280.5 | 2,043.3 | 545,078.8 | 3.312 |
| sparse-hot | 64 | Run + SSSE3 | 165.3 | 185.3 | 215.4 | 550.9 | 3,759,312.3 | 2.418 |
| sparse-hot | 64 | Fused | 155.3 | 170.3 | 205.3 | 1,146.9 | 2,475,138.2 | 2.131 |
| sparse-wide | 64 | Shipped switch | 576.0 | 616.1 | 706.2 | 24,724.4 | 2,281,374.9 | 9.653 |
| sparse-wide | 64 | itch-book | 210.4 | 220.4 | 280.5 | 756.2 | 1,328,688.2 | 3.185 |
| sparse-wide | 64 | Run + SSSE3 | 170.3 | 190.3 | 225.4 | 596.0 | 7,153,127.8 | 2.449 |
| sparse-wide | 64 | Fused | 150.3 | 170.3 | 200.3 | 520.9 | 1,383,842.4 | 2.207 |

## GCC · activity

| Input | Frames | Path | p50 | p90 | p99 | p99.9 | Max | Plain |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| dense-hot | 16 | Shipped switch | 130.2 | 160.3 | 180.3 | 395.7 | 2,772,636.4 | 7.751 |
| dense-hot | 16 | itch-book | 150.3 | 160.3 | 185.3 | 551.0 | 7,380,837.6 | 8.479 |
| dense-hot | 16 | Run + SSSE3 | 130.2 | 150.2 | 180.3 | 511.0 | 2,747,371.0 | 7.469 |
| dense-hot | 16 | Fused | 110.2 | 135.2 | 160.3 | 375.6 | 2,516,801.9 | 6.462 |
| dense-hot | 64 | Shipped switch | 420.7 | 470.8 | 571.0 | 18,767.2 | 3,090,684.1 | 6.783 |
| dense-hot | 64 | itch-book | 490.8 | 510.8 | 596.0 | 20,810.2 | 4,729,195.0 | 7.982 |
| dense-hot | 64 | Run + SSSE3 | 405.7 | 455.7 | 540.8 | 7,978.1 | 2,823,299.5 | 6.722 |
| dense-hot | 64 | Fused | 310.5 | 340.6 | 450.7 | 1,797.9 | 1,222,806.6 | 4.783 |
| dense-hot | 256 | Shipped switch | 1,562.8 | 1,678.0 | 2,529.1 | 77,248.0 | 2,042,590.8 | 6.874 |
| dense-hot | 256 | itch-book | 1,858.4 | 1,908.1 | 3,220.6 | 75,785.2 | 8,381,864.7 | 8.080 |
| dense-hot | 256 | Run + SSSE3 | 1,487.5 | 1,602.7 | 2,133.5 | 66,816.1 | 1,766,772.1 | 6.539 |
| dense-hot | 256 | Fused | 1,116.8 | 1,182.0 | 1,813.3 | 62,512.0 | 954,006.9 | 4.724 |
| dense-wide | 16 | Shipped switch | 370.6 | 570.9 | 806.3 | 4,617.5 | 4,377,248.4 | 24.967 |
| dense-wide | 16 | itch-book | 380.6 | 570.9 | 811.3 | 15,591.3 | 9,134,224.6 | 22.900 |
| dense-wide | 16 | Run + SSSE3 | 330.5 | 495.8 | 681.1 | 3,015.1 | 8,759,531.2 | 19.275 |
| dense-wide | 16 | Fused | 370.6 | 565.9 | 811.3 | 19,771.6 | 23,094,768.9 | 24.038 |
| dense-wide | 64 | Shipped switch | 1,377.3 | 1,888.2 | 3,120.5 | 70,203.1 | 7,484,879.0 | 23.859 |
| dense-wide | 64 | itch-book | 1,176.9 | 1,602.6 | 2,348.9 | 50,776.3 | 10,864,654.2 | 20.348 |
| dense-wide | 64 | Run + SSSE3 | 1,122.0 | 1,507.9 | 2,434.6 | 60,797.2 | 3,168,178.1 | 20.203 |
| dense-wide | 64 | Fused | 1,282.2 | 1,768.1 | 2,845.2 | 56,141.4 | 3,236,904.4 | 23.507 |
| dense-wide | 256 | Shipped switch | 4,507.2 | 6,670.6 | 27,053.0 | 148,912.1 | 5,192,134.9 | 21.115 |
| dense-wide | 256 | itch-book | 4,603.0 | 6,405.6 | 25,397.0 | 154,874.1 | 12,816,655.0 | 21.280 |
| dense-wide | 256 | Run + SSSE3 | 3,971.4 | 5,158.3 | 21,447.8 | 118,661.4 | 18,885,389.1 | 18.643 |
| dense-wide | 256 | Fused | 3,971.3 | 5,819.2 | 16,636.4 | 112,717.4 | 3,369,503.6 | 18.495 |
| mixed-hot | 64 | Shipped switch | 560.9 | 596.0 | 696.2 | 22,762.7 | 15,615,055.8 | 9.340 |
| mixed-hot | 64 | itch-book | 395.6 | 430.7 | 505.8 | 19,587.2 | 2,447,557.6 | 6.589 |
| mixed-hot | 64 | Run + SSSE3 | 460.8 | 505.9 | 581.0 | 20,804.7 | 6,549,894.7 | 7.770 |
| mixed-hot | 64 | Fused | 425.8 | 475.8 | 551.0 | 20,057.8 | 4,068,658.3 | 7.125 |
| mixed-wide | 64 | Shipped switch | 1,067.0 | 1,462.8 | 2,294.4 | 62,123.4 | 6,873,137.9 | 19.748 |
| mixed-wide | 64 | itch-book | 871.4 | 1,222.0 | 1,697.8 | 48,779.8 | 3,082,097.1 | 14.846 |
| mixed-wide | 64 | Run + SSSE3 | 881.5 | 1,237.1 | 1,928.2 | 48,271.6 | 16,892,828.0 | 15.056 |
| mixed-wide | 64 | Fused | 886.5 | 1,242.1 | 1,933.3 | 55,278.5 | 8,860,326.8 | 15.831 |
| sparse-hot | 64 | Shipped switch | 540.9 | 586.0 | 716.3 | 40,022.4 | 2,853,254.2 | 9.238 |
| sparse-hot | 64 | itch-book | 180.3 | 200.3 | 240.4 | 761.3 | 1,463,993.9 | 2.782 |
| sparse-hot | 64 | Run + SSSE3 | 165.3 | 185.3 | 230.4 | 591.0 | 1,633,218.5 | 2.424 |
| sparse-hot | 64 | Fused | 150.2 | 165.3 | 200.3 | 515.8 | 2,041,677.9 | 2.097 |
| sparse-wide | 64 | Shipped switch | 576.0 | 771.3 | 1,101.9 | 26,300.7 | 2,423,067.4 | 10.657 |
| sparse-wide | 64 | itch-book | 190.3 | 285.5 | 503.5 | 2,707.6 | 1,637,234.7 | 3.305 |
| sparse-wide | 64 | Run + SSSE3 | 170.3 | 240.4 | 420.7 | 1,317.2 | 3,206,286.8 | 2.755 |
| sparse-wide | 64 | Fused | 160.3 | 265.4 | 455.7 | 811.4 | 3,392,947.6 | 2.537 |

## After a sweep

64-frame activity calls. Counts are per process.

| Compiler | Keys | Path | Population | Bursts | p50 | p99 |
|---|---|---|---|---:|---:|---:|
| clang | hot | Shipped switch | After sweep | 2,048 | 606.0 | 1,081.8 |
| clang | hot | Shipped switch | Second burst | 2,047 | 495.8 | 771.3 |
| clang | hot | Shipped switch | Remaining | 61,441 | 475.8 | 671.1 |
| clang | hot | itch-book | After sweep | 2,048 | 500.8 | 1,001.7 |
| clang | hot | itch-book | Second burst | 2,047 | 405.6 | 706.2 |
| clang | hot | itch-book | Remaining | 61,441 | 385.7 | 575.9 |
| clang | hot | Run + SSSE3 | After sweep | 2,048 | 465.8 | 951.6 |
| clang | hot | Run + SSSE3 | Second burst | 2,047 | 365.6 | 636.1 |
| clang | hot | Run + SSSE3 | Remaining | 61,441 | 340.6 | 505.9 |
| clang | hot | Fused | After sweep | 2,048 | 525.9 | 1,036.7 |
| clang | hot | Fused | Second burst | 2,047 | 390.6 | 831.3 |
| clang | hot | Fused | Remaining | 61,441 | 360.6 | 596.0 |
| clang | wide | Shipped switch | After sweep | 2,048 | 1,246.9 | 3,029.9 |
| clang | wide | Shipped switch | Second burst | 2,047 | 1,161.8 | 2,669.2 |
| clang | wide | Shipped switch | Remaining | 61,441 | 1,156.8 | 2,689.3 |
| clang | wide | itch-book | After sweep | 2,048 | 1,191.9 | 2,574.3 |
| clang | wide | itch-book | Second burst | 2,047 | 1,116.8 | 3,010.2 |
| clang | wide | itch-book | Remaining | 61,441 | 1,096.7 | 2,389.0 |
| clang | wide | Run + SSSE3 | After sweep | 2,048 | 996.6 | 2,088.6 |
| clang | wide | Run + SSSE3 | Second burst | 2,047 | 901.5 | 1,807.9 |
| clang | wide | Run + SSSE3 | Remaining | 61,441 | 886.4 | 1,707.9 |
| clang | wide | Fused | After sweep | 2,048 | 1,287.1 | 2,519.0 |
| clang | wide | Fused | Second burst | 2,047 | 1,196.9 | 2,338.7 |
| clang | wide | Fused | Remaining | 61,441 | 1,171.9 | 2,133.4 |
| gcc | hot | Shipped switch | After sweep | 2,048 | 550.9 | 1,056.8 |
| gcc | hot | Shipped switch | Second burst | 2,047 | 450.7 | 811.4 |
| gcc | hot | Shipped switch | Remaining | 61,441 | 430.7 | 616.0 |
| gcc | hot | itch-book | After sweep | 2,048 | 570.9 | 1,031.7 |
| gcc | hot | itch-book | Second burst | 2,047 | 505.8 | 791.3 |
| gcc | hot | itch-book | Remaining | 61,441 | 495.8 | 681.1 |
| gcc | hot | Run + SSSE3 | After sweep | 2,048 | 540.9 | 1,046.6 |
| gcc | hot | Run + SSSE3 | Second burst | 2,047 | 435.7 | 821.3 |
| gcc | hot | Run + SSSE3 | Remaining | 61,441 | 410.8 | 621.0 |
| gcc | hot | Fused | After sweep | 2,048 | 490.8 | 956.6 |
| gcc | hot | Fused | Second burst | 2,047 | 345.5 | 626.0 |
| gcc | hot | Fused | Remaining | 61,441 | 320.5 | 510.8 |
| gcc | wide | Shipped switch | After sweep | 2,048 | 1,257.1 | 2,509.1 |
| gcc | wide | Shipped switch | Second burst | 2,047 | 1,176.9 | 2,444.3 |
| gcc | wide | Shipped switch | Remaining | 61,441 | 1,166.9 | 2,153.6 |
| gcc | wide | itch-book | After sweep | 2,048 | 1,227.2 | 2,374.3 |
| gcc | wide | itch-book | Second burst | 2,047 | 1,177.1 | 2,183.6 |
| gcc | wide | itch-book | Remaining | 61,441 | 1,162.1 | 2,043.7 |
| gcc | wide | Run + SSSE3 | After sweep | 2,048 | 1,036.8 | 2,279.3 |
| gcc | wide | Run + SSSE3 | Second burst | 2,047 | 956.6 | 2,109.0 |
| gcc | wide | Run + SSSE3 | Remaining | 61,441 | 931.6 | 2,008.8 |
| gcc | wide | Fused | After sweep | 2,048 | 1,212.1 | 2,870.0 |
| gcc | wide | Fused | Second burst | 2,047 | 1,142.0 | 2,524.4 |
| gcc | wide | Fused | Remaining | 61,441 | 1,116.9 | 2,229.0 |

## Callback presence

64-frame activity calls. Counts are per process.

| Compiler | Keys | Path | Population | Bursts | p50 | p99 |
|---|---|---|---|---:|---:|---:|
| clang | hot | Shipped switch | With callbacks | 54,272 | 530.9 | 641.0 |
| clang | hot | Shipped switch | No callbacks | 11,264 | 510.9 | 616.1 |
| clang | hot | itch-book | With callbacks | 54,272 | 220.4 | 300.5 |
| clang | hot | itch-book | No callbacks | 11,264 | 205.3 | 260.4 |
| clang | hot | Run + SSSE3 | With callbacks | 54,272 | 175.3 | 240.4 |
| clang | hot | Run + SSSE3 | No callbacks | 11,264 | 150.3 | 205.4 |
| clang | hot | Fused | With callbacks | 54,272 | 170.3 | 235.4 |
| clang | hot | Fused | No callbacks | 11,264 | 150.3 | 205.4 |
| clang | wide | Shipped switch | With callbacks | 54,272 | 596.0 | 1,151.9 |
| clang | wide | Shipped switch | No callbacks | 11,264 | 520.8 | 616.0 |
| clang | wide | itch-book | With callbacks | 54,272 | 235.4 | 721.2 |
| clang | wide | itch-book | No callbacks | 11,264 | 205.4 | 265.5 |
| clang | wide | Run + SSSE3 | With callbacks | 54,272 | 185.3 | 480.8 |
| clang | wide | Run + SSSE3 | No callbacks | 11,264 | 150.2 | 200.3 |
| clang | wide | Fused | With callbacks | 54,272 | 185.3 | 550.9 |
| clang | wide | Fused | No callbacks | 11,264 | 155.3 | 205.4 |
| gcc | hot | Shipped switch | With callbacks | 54,272 | 540.9 | 726.3 |
| gcc | hot | Shipped switch | No callbacks | 11,264 | 540.9 | 676.2 |
| gcc | hot | itch-book | With callbacks | 54,272 | 180.3 | 240.4 |
| gcc | hot | itch-book | No callbacks | 11,264 | 160.3 | 220.4 |
| gcc | hot | Run + SSSE3 | With callbacks | 54,272 | 170.3 | 235.4 |
| gcc | hot | Run + SSSE3 | No callbacks | 11,264 | 140.3 | 190.3 |
| gcc | hot | Fused | With callbacks | 54,272 | 150.2 | 200.3 |
| gcc | hot | Fused | No callbacks | 11,264 | 135.2 | 180.3 |
| gcc | wide | Shipped switch | With callbacks | 54,272 | 591.0 | 1,126.9 |
| gcc | wide | Shipped switch | No callbacks | 11,264 | 540.9 | 646.2 |
| gcc | wide | itch-book | With callbacks | 54,272 | 200.3 | 523.6 |
| gcc | wide | itch-book | No callbacks | 11,264 | 165.3 | 220.4 |
| gcc | wide | Run + SSSE3 | With callbacks | 54,272 | 180.3 | 435.7 |
| gcc | wide | Run + SSSE3 | No callbacks | 11,264 | 145.2 | 185.3 |
| gcc | wide | Fused | With callbacks | 54,272 | 160.3 | 465.8 |
| gcc | wide | Fused | No callbacks | 11,264 | 135.2 | 180.3 |

## Measurement diagnostics

Medians across all processes per session except for counts, worst calibration spread and the range of timer grids. Overhead is the ratio of instrumented to plain whole-pass time, using the same sequence of replay calls.

| Session | Processes | Clock p50 ns | Clock p99 ns | Overhead | Grid ticks | Worst calibration spread | Processes with an involuntary switch | Minor faults |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| A | 512 | 20.0 | 30.1 | 1.123× | 1–26 | 5.55% | 185 | 0 |
| B | 512 | 20.0 | 30.0 | 1.117× | 1–26 | 8.59% | 162 | 0 |
| C | 512 | 20.0 | 30.0 | 1.120× | 1–26 | 7.32% | 160 | 0 |

## Deferred updates

Separate Fused activity experiment. Ratios use the direct callback in this collection. Queue 8 postpones updates without a hint. Hint 8 and Hint 16 prefetch rows before queueing. The bracket includes the final drain.

| Compiler | Input | Callback | p50 | p99 | p99.9 | Plain | p99 ratios A / B / C | Median | Lower |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
| clang | mixed-wide | direct | 601.0 | 1,362.2 | 30,960.3 | 10.903 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| clang | mixed-wide | queue8 | 831.3 | 1,662.6 | 40,745.1 | 14.102 | 1.148 / 1.171 / 1.341 | 1.171× | 1 |
| clang | mixed-wide | hint8 | 646.0 | 1,051.7 | 26,176.5 | 11.149 | 0.866 / 0.826 / 0.792 | 0.826× | 10 |
| clang | mixed-wide | hint16 | 646.1 | 1,026.7 | 29,242.1 | 11.083 | 0.799 / 0.813 / 0.732 | 0.799× | 10 |
| gcc | mixed-wide | direct | 611.0 | 1,237.0 | 22,560.4 | 10.072 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| gcc | mixed-wide | queue8 | 916.4 | 1,802.8 | 38,021.7 | 15.082 | 1.542 / 1.442 / 1.348 | 1.442× | 0 |
| gcc | mixed-wide | hint8 | 661.1 | 1,071.7 | 23,051.8 | 11.060 | 0.871 / 0.972 / 0.738 | 0.871× | 8 |
| gcc | mixed-wide | hint16 | 641.0 | 1,011.6 | 24,018.0 | 10.606 | 0.883 / 0.927 / 0.723 | 0.883× | 10 |
| clang | sparse-wide | direct | 175.3 | 380.6 | 811.3 | 2.869 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| clang | sparse-wide | queue8 | 200.3 | 385.6 | 1,712.8 | 2.975 | 1.028 / 1.002 / 1.016 | 1.016× | 5 |
| clang | sparse-wide | hint8 | 180.3 | 345.6 | 666.1 | 2.678 | 0.942 / 0.889 / 0.848 | 0.889× | 10 |
| clang | sparse-wide | hint16 | 180.3 | 345.6 | 1,196.9 | 2.864 | 0.959 / 0.942 / 0.846 | 0.942× | 8 |
| clang | dense-hot | direct | 350.6 | 480.8 | 2,469.2 | 5.613 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| clang | dense-hot | queue8 | 611.0 | 861.4 | 31,494.8 | 10.399 | 1.794 / 1.793 / 1.753 | 1.793× | 0 |
| clang | dense-hot | hint8 | 626.0 | 866.4 | 34,595.8 | 10.475 | 3.203 / 1.783 / 1.765 | 1.783× | 0 |
| clang | dense-hot | hint16 | 651.0 | 906.5 | 30,328.6 | 11.134 | 1.874 / 1.872 / 1.858 | 1.872× | 0 |
| gcc | dense-wide | direct | 691.2 | 1,778.0 | 37,007.2 | 12.341 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| gcc | dense-wide | queue8 | 1,076.7 | 2,328.7 | 50,266.8 | 18.175 | 1.578 / 1.708 / 1.196 | 1.578× | 1 |
| gcc | dense-wide | hint8 | 806.3 | 1,692.9 | 48,408.5 | 13.739 | 4.768 / 1.044 / 0.725 | 1.044× | 7 |
| gcc | dense-wide | hint16 | 726.2 | 1,362.2 | 35,919.4 | 12.838 | 0.777 / 0.955 / 0.720 | 0.777× | 10 |
| gcc | sparse-wide | direct | 155.2 | 330.5 | 711.2 | 2.409 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| gcc | sparse-wide | queue8 | 170.3 | 350.6 | 906.5 | 2.425 | 1.113 / 1.045 / 0.860 | 1.045× | 4 |
| gcc | sparse-wide | hint8 | 160.3 | 335.5 | 731.2 | 2.393 | 1.000 / 0.968 / 0.850 | 0.968× | 8 |
| gcc | sparse-wide | hint16 | 160.3 | 330.5 | 706.1 | 2.376 | 1.049 / 0.921 / 0.817 | 0.921× | 7 |
| gcc | dense-hot | direct | 310.5 | 460.8 | 2,879.6 | 5.092 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| gcc | dense-hot | queue8 | 636.0 | 881.4 | 23,242.7 | 10.554 | 1.957 / 1.842 / 1.936 | 1.936× | 0 |
| gcc | dense-hot | hint8 | 691.1 | 941.5 | 23,027.1 | 11.735 | 2.118 / 2.177 / 2.056 | 2.118× | 0 |
| gcc | dense-hot | hint16 | 681.1 | 941.5 | 34,255.1 | 11.600 | 2.046 / 2.021 / 2.055 | 2.046× | 0 |
| clang | dense-wide | direct | 701.1 | 1,632.6 | 36,342.8 | 12.356 | 1.000 / 1.000 / 1.000 | 1.000× | — |
| clang | dense-wide | queue8 | 1,081.8 | 2,814.4 | 50,279.2 | 17.145 | 1.951 / 1.139 / 1.752 | 1.752× | 1 |
| clang | dense-wide | hint8 | 781.3 | 1,487.4 | 32,776.7 | 13.892 | 0.914 / 0.745 / 1.268 | 0.914× | 7 |
| clang | dense-wide | hint16 | 706.1 | 1,327.2 | 34,199.5 | 12.520 | 0.862 / 0.743 / 0.831 | 0.831× | 7 |
