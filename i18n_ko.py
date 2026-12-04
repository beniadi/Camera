# -*- coding: utf-8 -*-
"""Korean texts of Camera_GUI.py (i18n.py).  Key: the English text exactly as the code
writes it; a key with %s / %d / %g ... is a template (the values are put into the
Korean text in the same order, or by number with {0} {1} ...)."""

KO = {
    '&File': '파일(&F)',
    'Exit': '종료',
    '&Help': '도움말(&H)',
    'How to use': '사용 방법',
    'Language': '언어',
    'Full view (Home)': '전체 보기 (Home)',
    'Save the plot (PNG, PDF or SVG)': '플롯 저장 (PNG, PDF, SVG)',
    'Save plot': '플롯 저장',
    'could not draw the plot: %s': '플롯을 그릴 수 없습니다: {0}',
    'PNG (*.png);;PDF (*.pdf);;SVG (*.svg)': 'PNG (*.png);;PDF (*.pdf);;SVG (*.svg)',
    'Auto': '자동',
    'top': '상단',
    'bottom': '하단',
    'Log': '로그',
    'Refresh': '새로 고침',
    'Connect': '연결',
    'Disconnect': '연결 끊기',
    'Disconnected': '연결 끊김',
    'Basler Camera': 'Basler 카메라',
    '&Settings': '설정(&S)',
    'Open Image Folder': '이미지 폴더 열기',
    'Change Image Folder': '이미지 폴더 변경',
    'Camera': '카메라',
    'Pixel format': '픽셀 포맷',
    'Exposure': '노출 시간',
    'Gain': '게인',
    'Burst shoot': '버스트 촬영',
    'Exposure start': '노출 시작',
    'Exposure interval': '노출 간격',
    'Exposure end': '노출 끝',
    'Exposure time of the first image': '첫 번째 이미지의 노출 시간',
    'Exposure time added from one image to the next': '이미지마다 더해지는 노출 시간',
    'Exposure time of the last image': '마지막 이미지의 노출 시간',
    'File type': '파일 형식',
    'Images': '이미지 수',
    'Start burst': '버스트 시작',
    'Stop burst': '버스트 정지',
    'End must be ≥ Start': '끝 ≥ 시작 이어야 합니다',
    'For each exposure: connect, set exposure, capture, disconnect, save.\nAuto exposure and auto gain are off during the burst.':
        '각 노출 시간마다: 연결, 노출 설정, 촬영, 연결 해제, 저장.\n버스트 중에는 자동 노출과 자동 게인이 꺼집니다.',
    'Save to': '저장 위치',
    'Save': '저장',
    'Capture': '촬영',
    'Save one image with the current camera settings': '현재 카메라 설정으로 이미지 한 장 저장',
    'Connect the camera first': '먼저 카메라를 연결하세요',
    'Saved %s': '저장됨: {0}',
    '✓ Saved': '✓ 저장됨',
    '✗ Not saved': '✗ 저장 실패',
    'Not saved: %s': '저장되지 않음: {0}',
    'No image from the camera': '카메라에서 이미지가 오지 않습니다',
    'Save Camera Settings (.pfs) with Images': '이미지와 함께 카메라 설정 (.pfs) 저장',
    'Burst Analysis': '버스트 분석',
    'CSV File': 'CSV 파일',
    'Mean Intensity Plot': '평균 밝기 플롯',
    'Max Intensity Plot': '최대 밝기 플롯',
    'Percentile Plot (%s)': '백분위수 플롯 ({0})',
    'Also save the camera settings as a .pfs file (opens in pylon Viewer)\nnext to every captured image and once per burst':
        '촬영한 이미지마다, 그리고 버스트마다 한 번 카메라 설정을\n.pfs 파일로 함께 저장 (pylon Viewer에서 열림)',
    'Change': '변경',
    'Reset Image Folder': '이미지 폴더 초기화',
    'Back to Result/Images/YYMMDD in the program folder': '프로그램 폴더의 Result/Images/YYMMDD 로 되돌리기',
    'Select image folder': '이미지 폴더 선택',
    'No camera': '카메라 없음',
    'No image yet': '아직 이미지 없음',
    'intensity (DN)': '밝기 (DN)',
    'pixels': '픽셀 수',
    'min %d   max %d   mean %.1f   %.1f fps': '최소 {0}   최대 {1}   평균 {2}   {3} fps',
    'Burst %d / %d   %.1f µs   min %d   max %d   mean %.1f': '버스트 {0} / {1}   {2} µs   최소 {3}   최대 {4}   평균 {5}',
    'saturated %.2f %%': '포화 {0} %',
    'Camera range %.1f to %.1f µs': '카메라 범위 {0} ~ {1} µs',
    'Camera range %.2f to %.2f dB': '카메라 범위 {0} ~ {1} dB',
    'pypylon is not installed': 'pypylon 이 설치되어 있지 않습니다',
    'pypylon is not installed: pip install pypylon': 'pypylon 이 설치되어 있지 않습니다: pip install pypylon',
    'No Basler camera found': 'Basler 카메라를 찾을 수 없습니다',
    'No camera in the list - press Refresh': '목록에 카메라가 없습니다 - 새로고침을 누르세요',
    'Connected: %s (%s)': '연결됨: {0} ({1})',
    'Camera lost: %s': '카메라 연결 끊김: {0}',
    '%s failed: %s': '{0} 실패: {1}',
    'Pixel format %s not set: %s': '픽셀 포맷 {0} 설정 안 됨: {1}',
    'Save folder not usable: %s': '저장 폴더를 사용할 수 없습니다: {0}',
    'Burst: %d images to %s': '버스트: 이미지 {0}장 → {1}',
    'Image %d (%.1f µs) failed: %s': '이미지 {0} ({1} µs) 실패: {2}',
    'Save %s failed: %s': '{0} 저장 실패: {1}',
    'Burst done: %d of %d exposures saved': '버스트 완료: 노출 {1}개 중 {0}개 저장',
    'Burst stopped: %d of %d exposures saved': '버스트 정지: 노출 {1}개 중 {0}개 저장',
    'Spacing': '간격 방식',
    'Linear': '선형',
    'Linear: start + k × interval\nLog: equal ratios from start to end':
        '선형: 시작 + k × 간격\n로그: 시작부터 끝까지 같은 비율',
    'Exposures': '노출 수',
    'Number of exposure times from start to end': '시작부터 끝까지의 노출 시간 개수',
    'Averaged frames': '평균 프레임 수',
    'Frames captured at each exposure time and averaged into one image.\nMeasuring time = exposure time × frames.':
        '각 노출 시간에서 촬영해 한 장의 이미지로 평균하는 프레임 수.\n측정 시간 = 노출 시간 × 프레임 수.',
    'Mark saturated': '포화 표시',
    'Frame': '전체 프레임',
    'ROI %d × %d px': 'ROI {0} × {1} px',
    'Camera settings not saved: %s': '카메라 설정이 저장되지 않음: {0}',
    'Plot not saved: %s': '플롯이 저장되지 않음: {0}',
    'frame': '전체 프레임',
    'full scale': '최대값',
    'exposure time (µs)': '노출 시간 (µs)',
    'mean intensity (DN)': '평균 밝기 (DN)',
    'Stopping burst after the current image': '현재 이미지 후 버스트를 정지합니다',
    '%d images will be taken. Continue?': '이미지 {0}장을 촬영합니다. 계속하시겠습니까?',
    'Settings not saved: %s': '설정이 저장되지 않음: {0}',
}

# parts of long rich-text labels (replaced inside the text when the whole has no entry)
FRAGMENTS = ()


# Help -> How to use of Camera_GUI.py (the whole page; the English one is HELP_HTML there)
CAMERA_GUI_HELP = """
<h2>Basler 카메라 - 사용 방법</h2>
<h3>1. 연결</h3>
<p><b>카메라</b> 카드에서 카메라를 고르고 (<b>새로고침</b>은 카메라 목록을 다시 읽습니다)
<b>연결</b>을 누릅니다. 오른쪽에 실시간 이미지가 나타납니다. 픽셀 포맷, 노출 시간, 게인은 바로
적용됩니다. <b>자동</b>을 켜면 카메라가 값을 정하고, 입력칸에 카메라가 쓰는 값이 표시됩니다.</p>
<h3>2. 실시간 이미지</h3>
<ul>
<li>실시간 이미지는 항상 전체 프레임을 보여줍니다.</li>
<li><b>왼쪽 마우스 버튼</b>: 사각형을 끌어 <b>ROI</b>를 지정합니다. ROI를 확대한 실시간 창이 열립니다
(픽셀 하나하나가 선명하게 보입니다). 최소, 최대, 평균, 포화와 히스토그램이 ROI 안에서만 계산되고,
버스트마다 ROI 값도 기록됩니다. ROI 창을 닫으면 전체 프레임으로 돌아갑니다.</li>
<li><b>포화</b>: 최대값 (Mono8은 255, Mono12는 4095) 픽셀의 비율 - 하나도 없으면 초록, 하나라도
있으면 빨강. <b>포화 표시</b>는 그 픽셀을 이미지에서 빨갛게 칠합니다.</li>
<li>히스토그램은 로그 스케일이라 낮거나 높은 밝기의 적은 픽셀도 보입니다.
주황색 점선은 버스트 분석의 백분위수입니다 (p99.9: 픽셀의 99.9 %가 이 값 이하). 그 오른쪽의 주황색
영역은 가장 밝은 0.1 %입니다. 오른쪽 빨간 선은 포화입니다. 백분위수는 밝은 부분이 얼마나 밝은지를
보여줄 뿐, 포화를 감지하지는 않습니다 (p99.9가 최대값보다 낮아도 픽셀의 최대 0.1 %가 포화될 수 있음).
포화는 이미지 아래의 <b>saturated %</b>를 보고 0.00 %로 유지하세요.</li>
</ul>
<h3>3. 저장</h3>
<p><b>저장 위치</b>: 모든 이미지를 저장하는 폴더 (기본: 프로그램 폴더의 Result/Images/YYMMDD).
<b>변경</b>으로 다른 폴더를 고르고, 파일 &rarr; 이미지 폴더 초기화로 기본 폴더로 돌아갑니다.
폴더 이름을 클릭하면 폴더가 열립니다.
<b>촬영</b>은 현재 설정으로 실시간 이미지 한 장을 <i>YYMMDD_HHMMSS_exp&lt;µs&gt;us</i>로 저장하고,
옆에 카메라 설정 (.pfs)도 저장합니다 - 설정 &rarr; 이미지와 함께 카메라 설정 (.pfs) 저장 에서 켜고 끕니다.
이미지가 디스크에 저장되면 버튼이 1초 동안 초록색(<b>&#10003; 저장됨</b>)이 되고 미리보기가 하얗게
깜박입니다. 빨간색(<b>&#10007; 저장 실패</b>)은 저장되지 않았다는 뜻이며, 이유는 상태 표시줄과 버튼의
툴팁에 나옵니다.</p>
<h3>4. 버스트 촬영</h3>
<p>버스트의 노출 시간마다 프로그램이 카메라에 연결하고, 노출을 설정하고, 프레임을 촬영한 뒤
연결을 끊고 저장합니다. 버스트 중에는 자동 노출과 자동 게인이 꺼지고, 게인은 카메라 카드의
값을 씁니다.</p>
<ul>
<li><b>간격 방식 선형</b>: 노출 시작, 시작 + 간격, 시작 + 2&times;간격, .. 노출 끝까지.</li>
<li><b>간격 방식 로그</b>: 시작부터 끝까지 같은 비율로 <b>노출 수</b>만큼의 노출 시간 - 짧은 노출에서
촘촘하고 긴 노출에서 듬성듬성합니다 (예: 10 µs ~ 100 ms).</li>
<li><b>평균 프레임 수</b>: 각 노출 시간에서 연속으로 촬영해 (기본 1) 픽셀마다 평균한 한 장의 이미지로
저장합니다 (이름에 _avg10). 측정 시간은 노출 시간 &times; 프레임 수입니다 (1 ms &times; 10 = 10 ms).
TIFF는 평균값을 그대로 (32비트 float), PNG는 카메라 비트 수로 반올림해 저장합니다. CSV에는 프레임
평균값의 표준편차도 기록됩니다.</li>
<li><b>이미지 수</b>: 노출 시간마다 한 장.</li>
</ul>
<p>버스트마다 저장 폴더 안에 새 폴더가 만들어집니다: <i>Burst_&lt;번호&gt;_&lt;HHMMSS&gt;</i>,
예: <i>Burst_1_103010</i>, <i>Burst_2_141522</i> - 버스트 번호 (저장 폴더별, 기본 폴더라면 날짜별)와 시작 시각. 촬영 이미지는 저장 폴더에 바로 저장됩니다.</p>
<p>한 버스트의 파일 (같은 시각 표시): 이미지, 그리고 설정 &rarr; 버스트 분석 에서 각각 켜고 끄는 파일:</p>
<ul>
<li><i>burst_&lt;시각&gt;.csv</i>: 설정한 노출과 읽은 노출, 게인, 평균, 프레임 평균의 표준편차, 최대,
99.9 백분위수 (p99.9), 포화 비율 - 전체 프레임과 ROI.</li>
<li>통계마다 노출 시간에 대한 플롯 하나씩, 각각 별도 파일: <i>burst_&lt;시각&gt;_mean.png</i>,
<i>_max.png</i>, <i>_p99.9.png</i>. 각 플롯에는 <b>전체 프레임</b> (이미지의 모든 픽셀)과, ROI를 그렸다면
<b>ROI</b> (그 안의 픽셀만)가 두 번째 선으로 함께 표시됩니다. 녹색 원은 <b>최적점</b>을
표시합니다: 아직 포화되지 않은 가장 긴 노출 시간 (ROI가 있으면 ROI, 없으면 전체 프레임) - 유효한
가장 밝은 이미지입니다. 로그 간격 버스트에서도 노출 축에 읽기 쉬운 숫자가 표시됩니다.</li>
</ul>
<p><b>평균</b>: 모든 픽셀의 평균 (어두운 배경이 값을 낮춤 - 밝은 부분에 ROI를 그리세요). <b>최대</b>: 가장 밝은
픽셀; <b>p99.9</b>: 픽셀의 99.9 %가 그보다 어두운 값 - 튀는 픽셀 하나에 흔들리지 않는 밝은 부분의 값. 최대와
p99.9는 평균한 이미지에서 구하므로 평균 프레임 수를 늘리면 더 안정됩니다; 포화는 원래 프레임에서 셉니다.
<i>burst_&lt;시각&gt;.pfs</i> (카메라 설정, pylon Viewer에서 열림; 설정 &rarr; 이미지와 함께 카메라 설정 (.pfs) 저장 이 켜져 있을 때만).</p>
<h3>5. 설정</h3>
<p>설정 &rarr; 언어: 영어 또는 한국어. 이 창의 모든 설정은 다음 실행 때도 유지됩니다
(Config/camera_gui_settings.json).</p>
"""
