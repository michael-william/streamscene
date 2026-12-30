# StreamScene for Apple TV

Shows your TV stream full screen. Same feed, address and approval as the web page
(`streamscene/api/routes/tv.py`); the server needs nothing extra. Needs tvOS 16 or newer.

## Install from a Mac

1. Install Xcode from the App Store. When it asks, add tvOS.
2. Open `StreamScene.xcodeproj`. Click StreamScene at the top of the left column, then
   StreamScene under **Targets**, then **Signing & Capabilities**, and choose your **Team** (add
   your Apple account if the list is empty). If Xcode says the bundle identifier is taken,
   change it to any other name.
3. On the Apple TV, on the same Wi-Fi as the Mac: Settings > Remotes and Devices > Remote App
   and Devices. Leave it open.
4. In Xcode: Xcode > Open Developer Tool > Device Hub. Click **+**, **Pair Nearby Device...**,
   choose Apple TV, select yours, click Next and type the PIN it shows.
   (Before Xcode 27: Window > Devices and Simulators.)
5. Pick the Apple TV at the top of the Xcode window and press Run (the triangle).

To try it without an Apple TV, pick an Apple TV simulator in step 5.

With a free Apple account the app stops opening after 7 days: press Run again. With the paid
Apple Developer Program it lasts a year.

## Use

Type the 8 letters and numbers at the end of your TV address (Devices page), then allow the
number on your phone. After that it starts by itself when opened. Play/Pause on the remote
lets you use another code.
