Copy these files to the root folder of trackinsights.org, then add these lines inside <head> on every page:

<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">

icon-192.png and icon-512.png are for Android home screens.

Link preview (what shows when someone shares a trackinsights.org link): upload "Link preview image.png" to the site root and add:

<meta property="og:image" content="https://trackinsights.org/Link-preview-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">

(Rename the file without spaces when you upload it.)
