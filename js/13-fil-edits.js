/* 13-fil-edits.js
 *
 * Le fil des edits: affichage, mesure du temps passe, j'aime, retri.
 *
 * Charge par index.html, dans l'ordre. Script classique et non module:
 * une page ouverte en file:// ne peut pas charger de module — le navigateur
 * y voit une requete inter-origines et la refuse. Tous ces fichiers
 * partagent donc la meme portee globale, exactement comme quand ils ne
 * faisaient qu'un. L'ordre compte: il est celui de la liste dans la page.
 */
"use strict";
/* ==================================================== fil des edits == */
/* Niveau sonore des edits, mesure une fois pour toutes.
   D'un fichier a l'autre l'ecart atteint 30 dB: le plus fort tape a -2,1 LUFS,
   le plus faible a -31,7. La table dit de combien baisser chacun pour qu'ils
   sortent tous au meme niveau, -20 LUFS. Une balise <video> ne sait que
   baisser le son, jamais le monter: les 22 edits deja plus faibles que -20 ne
   sont donc pas dans la table et passent tels quels. Ce sont les seuls qui
   restent en retrait, et seul un reencodage du fichier les remonterait.
   Un edit ajoute apres la mesure vaut 1: il ne change pas de niveau.
   Le 17/12/2026: 34 lignes d'edits supprimes retirees, 3 edits convertis
   (remis droits, .mov en .mp4) suivis sous leur nouveau nom — remesures,
   leur son n'avait pas bouge.
   Pour refaire la mesure d'un fichier:
     ffmpeg -i <fichier> -af ebur128=framelog=quiet -f null -    (ligne « I: »)
     gain = 10 ^ ((-20 - I) / 20), borne entre 0,1 et 1 */
const ED_GAINS = {
  "Dragon Ball Super/edits/v12044gd0000d9use4nog65vqem114b0.mov": 0.501,
  "Dragon Ball Super/edits/v14044g50000dad10nfog65jn3vgr8r0.mov": 0.427,
  "Dragon Ball Super/edits/v1c044g50000dabgs07og65jk5n7ukn0.mov": 0.224,
  "Dragon Ball Super/edits/v26044gc0000dae4qtvog65kej9ug3cg.mov": 0.211,
  "Dragon Ball Z/edits/v12025gd0000d9s7ht7og65jsds7beu0.mov": 0.24,
  "Dragon Ball Z/edits/v12044gd0000d41v2anog65ob1nv7ntg.mov": 0.457,
  "Dragon Ball Z/edits/v15025gf0000d56t8dnog65okv9e7r5g.mp4": 0.191,
  "Dragon Ball Z/edits/v26044gc0000dae0tbnog65gdjnnq8a0.mov": 0.226,
  "Game-of-Thrones-1080p-vostfr-multisub/edits/v10025g50000d45njffog65qu8m81dp0.mov": 0.295,
  "Game-of-Thrones-1080p-vostfr-multisub/edits/v14044g50000d33fmtnog65rccdsled0.mov": 0.367,
  "Game-of-Thrones-1080p-vostfr-multisub/edits/v24025gl0000d2vfhc7og65panq0i72g.mov": 0.668,
  "Game-of-Thrones-1080p-vostfr-multisub/edits/v24025gl0000d36314vog65l0kn8vl90.mov": 0.316,
  "Game-of-Thrones-1080p-vostfr-multisub/edits/v24044gl0000d4gpie7og65uugm540vg.mov": 0.582,
  "chainsaw-man-720p-vostfr/edits/v09025g40000d4ct237og65pt6d7mgeg.mov": 0.172,
  "cyberpunk-edgerunners-1080p-vostfr-multisub/edits/v15044gf0000d9b5pffog65pvpd68390.mov": 0.398,
  "cyberpunk-edgerunners-1080p-vostfr-multisub/edits/v24044gl0000da3p4gnog65pu92l3oag.mov": 0.891,
  "death-note-720p-vostfr/edits/ScreenRecording_09-05-2026 10-53-06_1.mov": 0.292,
  "death-note-720p-vostfr/edits/export_1788603271095.mov": 0.437,
  "death-note-720p-vostfr/edits/v10025g50000d8nsmj7og65la8vji9pg.mov": 0.232,
  "death-note-720p-vostfr/edits/v12044gd0000da2ja0fog65g8lr1jr70.mov": 0.653,
  "death-note-720p-vostfr/edits/v12044gd0000dad25o7og65sgm4ai530.mov": 0.653,
  "death-note-720p-vostfr/edits/v14044g50000d9qfol7og65jj9jkqms0.mov": 0.537,
  "death-note-720p-vostfr/edits/v15044gf0000da7psqvog65lpj6bc49g.mov": 0.316,
  "death-note-720p-vostfr/edits/v1c025g50000d9ju567og65up9rohfi0.mov": 0.389,
  "death-note-720p-vostfr/edits/v1c044g50000d8v5ttnog65nrk4j0n70.mov": 0.305,
  "death-note-720p-vostfr/edits/v1c044g50000d911cr7og65hnhqr7k80.mov": 0.468,
  "death-note-720p-vostfr/edits/v1c044g50000d94b1hfog65rf1m7nos0.mov": 0.531,
  "death-note-720p-vostfr/edits/v1c044g50000d988m4fog65highn4clg.mov": 0.495,
  "death-note-720p-vostfr/edits/v1c044g50000d9irfcfog65vu1pado3g.mov": 0.519,
  "death-note-720p-vostfr/edits/v1c044g50000da2laivog65r2k3dkuj0.mov": 0.525,
  "death-note-720p-vostfr/edits/v24044gl0000da7hu97og65m3brgih20.mov": 0.219,
  "death-note-720p-vostfr/edits/v24044gl0000dad9vsfog65gb0ccjiag.mov": 0.343,
  "death-note-720p-vostfr/edits/v26044gc0000d9d8c6fog65lcn762teg.mov": 0.309,
  "death-note-720p-vostfr/edits/v26044gc0000d9rlstnog65r9k0lu02g.mov": 0.359,
  "death-note-720p-vostfr/edits/v26044gc0000d9vjio7og65glfb82nh0.mov": 0.229,
  "death-note-720p-vostfr/edits/v26044gc0000da5k06vog65ss7v6tu8g.mov": 0.279,
  "demon-slayer-720p-vostfr/edits/v14044g50000dadpr3vog65u66petia0.mov": 0.407,
  "invincible-1080p-vostfr/edits/v12044gd0000d7anhpfog65hpa452vrg.mov": 0.495,
  "invincible-1080p-vostfr/edits/v14044g50000d6t9k3fog65ut3cr9p90.mov": 0.708,
  "invincible-1080p-vostfr/edits/v14044g50000d6vd8ufog65kehmmhe3g.mov": 0.232,
  "invincible-1080p-vostfr/edits/v15044gf0000d5h670vog65i1gvveodg.mov": 0.556,
  "invincible-1080p-vostfr/edits/v15044gf0000d71gs97og65hl8an0mvg.mov": 0.412,
  "invincible-1080p-vostfr/edits/v1c044g50000d6tl22vog65vjmrp6tv0.mov": 0.351,
  "invincible-1080p-vostfr/edits/v1c044g50000d7meelnog65ms95s6k60.mov": 0.363,
  "invincible-1080p-vostfr/edits/v24044gl0000d6g70snog65kofvgelk0.mov": 0.24,
  "invincible-1080p-vostfr/edits/v24044gl0000d70ju07og65jq6m8k7mg.mov": 0.209,
  "invincible-1080p-vostfr/edits/v26044gc0000d383e77og65sf20h1o00.mov": 0.437,
  "jujutsu-kaisen-720p-vostfr/edits/export_1788008560318.mov": 0.407,
  "jujutsu-kaisen-720p-vostfr/edits/export_1788687175580.mov": 0.389,
  "jujutsu-kaisen-720p-vostfr/edits/export_1788707199935.mov": 0.537,
  "chainsaw-man-720p-vostfr/edits/v09025g40000d3igcmfog65jp2hh6mh0.mov": 0.221,
  "jujutsu-kaisen-720p-vostfr/edits/v12025gd0000dadat5vog65t2k4tpimg.mov": 0.266,
  "jujutsu-kaisen-720p-vostfr/edits/v12044gd0000d8q3kdvog65jom7o42pg.mov": 0.741,
  "jujutsu-kaisen-720p-vostfr/edits/v12044gd0000d93dkqfog65ibh7pmr1g.mov": 0.422,
  "jujutsu-kaisen-720p-vostfr/edits/v14025g50000d9hlr57og65v43ashfd0.mov": 0.176,
  "jujutsu-kaisen-720p-vostfr/edits/v14044g50000d9trnp7og65kfq5lge00.mov": 0.531,
  "jujutsu-kaisen-720p-vostfr/edits/v14044g50000dadgcvnog65uqpi5aiog.mov": 0.473,
  "jujutsu-kaisen-720p-vostfr/edits/v14044g50000dae3tofog65r521krclg.mov": 0.427,
  "jujutsu-kaisen-720p-vostfr/edits/v15044gf0000d4mqqrfog65opb9675r0.mov": 0.407,
  "jujutsu-kaisen-720p-vostfr/edits/v15044gf0000da5444fog65pmcn82j70.mov": 0.182,
  "jujutsu-kaisen-720p-vostfr/edits/v15044gf0000dade56nog65hh0nijlf0.mov": 0.219,
  "jujutsu-kaisen-720p-vostfr/edits/v1c025g50000dadlhjnog65pd12e0pvg.mov": 0.209,
  "jujutsu-kaisen-720p-vostfr/edits/v24025gl0000d43pumnog65soe4c08kg.mov": 0.188,
  "jujutsu-kaisen-720p-vostfr/edits/v24025gl0000d8ra4enog65j7v9tsmqg.mov": 0.285,
  "jujutsu-kaisen-720p-vostfr/edits/v24044gl0000d5g4tbnog65qqkupupj0.mp4": 0.716,
  "jujutsu-kaisen-720p-vostfr/edits/v24044gl0000d96njj7og65qb16utbh0.mov": 0.38,
  "jujutsu-kaisen-720p-vostfr/edits/v26044gc0000da9dkq7og65ul5k3lbu0.mov": 0.324,
  "jujutsu-kaisen-720p-vostfr/edits/v26044gc0000daelhcvog65r0gk4t380.mov": 0.207,
  "mushoku-tensei-1080p-vostfr-multisub/edits/ScreenRecording_07-30-2026 14-04-31_1.mov": 0.305,
  "mushoku-tensei-1080p-vostfr-multisub/edits/any_more_wifes.MOV": 0.313,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1784916812383.mov": 0.7,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785332900917_rotated_gauche.mp4": 0.531,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785335429622.mov": 0.923,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785357893558.mov": 0.452,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785410456201.mov": 0.372,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785413399607.mov": 0.501,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785433237919.mov": 0.617,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785451827098_rotated_gauche.mp4": 0.55,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785497722085.mov": 0.841,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785512953958.mov": 0.624,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785560404618.mov": 0.422,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785618541776.mov": 0.462,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1785675935929.mov": 0.61,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1787767714319.mov": 0.507,
  "mushoku-tensei-1080p-vostfr-multisub/edits/export_1787917012185.mov": 0.479,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v10025g50000dad61unog65mgodhv45g.mp4": 0.138,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d7sfqsvog65jr69r05t0.mov": 0.427,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d8287rfog65ioetk5t80.mov": 0.372,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d8is9nnog65qgti86vpg.mov": 0.335,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d8np35vog65pas88hd40.mov": 0.589,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d8q4qr7og65hs59mt4ig.mov": 0.219,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d94iu2fog65vkpvrg2pg.mov": 0.412,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d959kbnog65pln3jdq5g.mov": 0.299,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d980vefog65v20oq3oj0.mov": 0.174,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d9aiqrfog65goavnv0kg.mov": 0.661,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d9c1cdvog65ienv7nto0.mov": 0.871,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d9is0vfog65rtogebhcg.mov": 0.813,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d9jcgtvog65r8b6jhp4g.mov": 0.226,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v12044gd0000d9qhkivog65me62tmii0.MP4": 0.229,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d8on47vog65ik1qghqjg.mov": 0.214,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d97odc7og65m9br3smjg.mov": 0.452,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d9c9tsfog65kl1aufsf0.mov": 0.389,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d9hi92vog65og5d3u380.mov": 0.214,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d9l55gnog65urbfe096g.mov": 0.257,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14025g50000d9qr7f7og65tn7slgh7g.mov": 0.313,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14044g50000d956ujfog65j811eivp0.mov": 0.452,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14044g50000d97urpnog65hn60mvuk0.mov": 0.331,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14044g50000d9a1pdnog65o0r5tmkj0.mov": 0.224,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v14044g50000d9ghcmnog65s0i8kvkhg.mov": 0.394,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15025gf0000d97j677og65p2qm3b7e0.MP4": 0.232,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15025gf0000d9egko7og65i5rnghsl0.mov": 0.157,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15044gf0000d9art9fog65sregpqd0g.mov": 0.813,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15044gf0000d9e7pd7og65jf2rbvk90.mov": 0.575,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15044gf0000d9hb61nog65srelgdupg.mov": 0.219,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v15044gf0000da13hmnog65qg5cna7ug.mov": 0.412,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c025g50000d8sgrg7og65hm56bl9vg.mov": 0.251,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c025g50000d955sffog65mp2fdtlcg.mov": 0.282,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c025g50000d9e2d17og65peaob5p70.mov": 0.195,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c025g50000da9s9tvog65n2j58giqg.mov": 0.127,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d8bt0tnog65j19647040.mov": 0.372,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d8c33fvog65vf8qfegng.mov": 0.624,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d8h5dfvog65s5c51dgtg.mov": 0.184,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d9h00p7og65lfhk0tmng.mov": 0.305,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d9i0lh7og65loqp4ptl0.mov": 0.832,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d9l5857og65ge5v49230.mov": 0.285,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v1c044g50000d9o7b5nog65ue6tmro2g.mov": 0.624,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24025gl0000d8upg6fog65h200our9g.mov": 0.272,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24025gl0000d9b58f7og65ta3a83rj0.mov": 0.638,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24025gl0000da4ugpfog65h14p3nd70.mov": 0.224,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d82r937og65tc311mrl0.mov": 0.266,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d86v6bnog65nh98kta20.mov": 0.367,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d96p8hnog65qojqq1epg.mov": 0.372,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d986hb7og65o5jj7b5rg.mov": 0.251,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d9if4g7og65ofr6pedn0.mov": 0.224,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d9jrj7vog65qqa1c39e0.mov": 0.245,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v24044gl0000d9n460nog65q3bt2q2s0.MP4": 0.295,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d85d4cfog65q6mni2fe0.mov": 0.398,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d8qo1j7og65nmvb9bj80.mov": 0.955,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d959conog65n2no4bkfg.mov": 0.638,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d97ft8vog65k5pespptg.mov": 0.813,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d98fcdvog65i2gmll2eg.mp4": 0.462,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d9a0ns7og65teu7lclgg.mov": 0.452,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d9b8ionog65k406tdgcg.mov": 0.245,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d9bkq5vog65rsluadrc0.mov": 0.61,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d9hqttnog65i2gmmhdug.mov": 0.75,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000d9t0vlfog65ssotpqrv0.mov": 0.462,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000da1an5fog65v9on8cm9g.mov": 0.24,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v26044gc0000daa5quvog65ott0qrpig.mov": 0.316,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v29025g50000d9aip47og65h5f9ic040.mov": 0.575,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v29025g50000d9aqtj7og65qp36bcbjg.mov": 0.501,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v29025g50000da6tli7og65jvcum1kf0.mov": 0.292,
  "mushoku-tensei-1080p-vostfr-multisub/edits/v29025g50000daccml7og65o4dtbptb0.mov": 0.197,
  "rick-et-morty-1080p-vostfr/edits/ScreenRecording_07-30-2026 10-52-43_1.mov": 0.335,
  "rick-et-morty-1080p-vostfr/edits/ScreenRecording_09-06-2026 17-05-58_1.mov": 0.407,
  "rick-et-morty-1080p-vostfr/edits/export_1786057050792.mov": 0.417,
  "rick-et-morty-1080p-vostfr/edits/export_1788707272831.mov": 0.501,
  "rick-et-morty-1080p-vostfr/edits/export_1788707413791.mov": 0.582,
  "rick-et-morty-1080p-vostfr/edits/v12044gd0000d97b127og65u4v90241g.mov": 0.575,
  "rick-et-morty-1080p-vostfr/edits/v12044gd0000da8gk3fog65lhmus4neg.mov": 0.531,
  "rick-et-morty-1080p-vostfr/edits/v12044gd0000dackm17og65t32nqkuag.mov": 0.197,
  "rick-et-morty-1080p-vostfr/edits/v14025g50000da0utsvog65lsbqc05qg.mov": 0.343,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000d9ji0gfog65m5drd9u7g.mov": 0.61,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000d9upi1vog65olvbb67m0.mov": 0.266,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000da1i5gfog65r85ahpa00.mov": 0.407,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000da4glo7og65ndtqpvo7g.MP4": 0.26,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000da65pnnog65p4d8312j0.mp4": 0.468,
  "rick-et-morty-1080p-vostfr/edits/v14044g50000da852mfog65m9rbi21u0.mov": 0.389,
  "rick-et-morty-1080p-vostfr/edits/v15044gf0000d9aiplnog65gl3j33egg.mov": 0.457,
  "rick-et-morty-1080p-vostfr/edits/v1c044g50000d8mn3inog65qt8g2gsh0.mov": 0.596,
  "rick-et-morty-1080p-vostfr/edits/v1c044g50000d9ssgkfog65m8tcjr080.mov": 0.257,
  "rick-et-morty-1080p-vostfr/edits/v1c044g50000dac5a2nog65pogq1aum0.mov": 0.692,
  "rick-et-morty-1080p-vostfr/edits/v24044gl0000d9lpnmvog65ofchog0h0.mov": 0.363,
  "rick-et-morty-1080p-vostfr/edits/v24044gl0000dadf3jvog65nv7nkn7lg.mov": 0.272,
  "rick-et-morty-1080p-vostfr/edits/v24044gl0000dadtjq7og65tlts9vof0.mov": 0.452,
  "shingeki-no-kyojin-720p-vostfr/edits/v29025g50000d95gihvog65v4lqna4jg.mp4": 0.272,
  "the-quintessential-quintuplets-720p-vostfr/edits/export_1788707280513.mov": 0.617,
  "the-quintessential-quintuplets-720p-vostfr/edits/v1c044g50000dad9ip7og65l794fivlg.mov": 0.944,
  "tokyo-ghoul-1080p-vostfr/edits/v1c025g50000d98i61nog65vugk15ju0.mov": 0.158,
  "tokyo-ghoul-1080p-vostfr/edits/v1c025g50000d9bpiivog65kik0tiav0.mov": 0.214,
  "tokyo-ghoul-1080p-vostfr/edits/v1c025g50000dadum7fog65jv7c13csg.mov": 0.186
};
/* Un fil vertical: une video par ecran, on fait defiler au pouce ou a la
   molette. Une seule source a la fois est branchee — ouvrir 116 fichiers
   d'un coup mettrait l'onglet a genoux — et on garde juste le voisinage
   pret pour que le suivant demarre sans attendre. */
const ED = $('#edits');
let edCtx = null, edObs = null, edCible = null, edCibleT = 0, edVuT = 0;
const edSrcs = new Map();            // index -> { url, revoke } (null = en cours)

const SVG_SON   = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 8.5a5 5 0 0 1 0 7"/></svg>';
const SVG_MUET  = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="m17 9 4 6m0-6-4 6"/></svg>';
const SVG_COEUR = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 20.3 4.6 13a4.8 4.8 0 0 1 0-6.8 4.8 4.8 0 0 1 6.8 0l.6.6.6-.6a4.8 4.8 0 0 1 6.8 0 4.8 4.8 0 0 1 0 6.8z"/></svg>';
const SVG_COEUR_PLEIN = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 20.3 4.6 13a4.8 4.8 0 0 1 0-6.8 4.8 4.8 0 0 1 6.8 0l.6.6.6-.6a4.8 4.8 0 0 1 6.8 0 4.8 4.8 0 0 1 0 6.8z"/></svg>';
const SVG_LIRE  = '<svg width="30" height="30" viewBox="0 0 24 24" fill="currentColor"><path d="m7 4 13 8-13 8z"/></svg>';

const ED_RATES = [1, 1.5, 2];
function edRate(){
  const v = store.get('edRate', 1);
  return ED_RATES.includes(v) ? v : 1;
}
function paintEdRate(){
  const b = $('#edRate'), txt = (edRate() + '').replace('.', ',') + '×';
  b.textContent = txt;
  b.classList.toggle('vite', edRate() !== 1);
  b.setAttribute('aria-label', 'Vitesse de lecture : ' + txt);
  b.title = 'Vitesse : ' + txt + ' (cliquer pour changer)';
}

/** Format, poids, et la definition reelle des que le fichier l'a annoncee. */
function edLegende(e, v){
  if (S.shared && !S.estHote) return '';
  const bouts = [String(e.ext).toUpperCase(), fmtSize(e.size)];
  if (v && v.videoWidth) bouts.push(v.videoWidth + ' × ' + v.videoHeight);
  return bouts.join(' · ');
}

function edMuted(){ return store.get('edMute', false) === true; }
function edVolume(){
  const v = store.get('edVol', 1);
  return typeof v === 'number' && isFinite(v) ? Math.max(0, Math.min(1, v)) : 1;
}
/**
 * Le volume reellement pose sur la balise, pour un edit donne.
 *
 * Les edits ne viennent pas du meme endroit et n'ont pas ete montes par les
 * memes gens: d'un fichier a l'autre le niveau saute de plus de 20 dB, et on
 * passe son temps sur la molette. ED_GAINS porte, pour chacun, de combien il
 * faut le baisser pour qu'ils s'entendent tous pareil. Un fichier absent de la
 * table (un edit ajoute depuis la mesure) vaut 1: il passe tel quel, comme
 * avant. La glissiere reste le niveau general, par-dessus.
 */
/* Repli par nom de fichier: la table est indexee par chemin, or un dossier
   renomme change tous les chemins d'un coup et les edits repartiraient au
   volume d'origine, sans que rien ne le signale. Les noms sortis de TikTok
   sont uniques, ils suffisent a retrouver la mesure. Deux mesures sous le
   meme nom ne disent plus laquelle est la bonne: ce nom-la n'a plus de repli
   (il passe a 1) et la console le signale, plutot que le dernier gagne. */
let edGainsParNom = null;
/* La mesure posee par outils/mesurer_edits.py dans le bibliotheque.json de la
   serie (« gains_edits ») passe avant la table: elle suit les fichiers ajoutes
   et convertis sans toucher au code. La table reste le repli. */
function edGainDe(rel){
  const m = S.gains && S.gains[rel];
  if (typeof m === 'number' && m > 0) return m;
  if (typeof ED_GAINS[rel] === 'number') return ED_GAINS[rel];
  if (!edGainsParNom){
    edGainsParNom = {};
    for (const k of Object.keys(ED_GAINS)){
      const nom = k.slice(k.lastIndexOf('/') + 1);
      if (nom in edGainsParNom && edGainsParNom[nom] !== ED_GAINS[k]){
        if (edGainsParNom[nom] !== null) console.warn('ED_GAINS: deux mesures pour « ' + nom + ' », repli par nom coupé');
        edGainsParNom[nom] = null;
      } else edGainsParNom[nom] = ED_GAINS[k];
    }
  }
  const g = edGainsParNom[String(rel).slice(String(rel).lastIndexOf('/') + 1)];
  return typeof g === 'number' ? g : 1;
}
function edVolumeDe(e){
  return Math.max(0, Math.min(1, edVolume() * (e ? edGainDe(e.rel) : 1)));
}
/** Le dernier volume non nul: le haut-parleur le rend quand la jauge est tout en bas. */
function edVolumeAvant(){
  const v = store.get('edVolAvant', .5);
  return typeof v === 'number' && v > 0 && v <= 1 ? v : .5;
}
/* Sur iPhone, video.volume ne fait rien: la jauge affichait 50 % et l'edit
   jouait a 100 %, gains compris. Le son passe alors par Web Audio (un
   GainNode), qui marche pour une video de la meme origine — le cas du lien.
   Seulement une fois le contexte reveille par un geste: endormi, il rendrait
   la video muette, ce qui serait pire que trop fort. */
let edAudio = null;
const edNoeuds = new WeakMap();
function edNoeudSon(v){
  if (VOLUME_REGLABLE || !v) return null;
  const C = window.AudioContext || window.webkitAudioContext;
  if (!C) return null;
  if (!edAudio){ try { edAudio = new C(); } catch(e){ return null; } }
  if (edAudio.state !== 'running') return null;
  let g = edNoeuds.get(v);
  if (!g){
    try {
      const src = edAudio.createMediaElementSource(v);
      g = edAudio.createGain();
      src.connect(g); g.connect(edAudio.destination);
      edNoeuds.set(v, g);
    } catch(e){ return null; }
  }
  return g;
}
/** Le volume de cet edit (jauge x gain), sur la balise ou par Web Audio. */
function edPoserSon(v, e){
  if (!v) return;
  const n = edVolumeDe(e);
  const g = edNoeudSon(v);
  if (g) g.gain.value = n; else v.volume = n;
}
// le premier geste reveille le contexte (iPhone): les edits suivants passent par lui
addEventListener('pointerdown', () => {
  if (VOLUME_REGLABLE) return;
  const C = window.AudioContext || window.webkitAudioContext;
  if (!C) return;
  if (!edAudio){ try { edAudio = new C(); } catch(e){ return; } }
  if (edAudio.state === 'suspended') edAudio.resume().catch(() => {});
}, true);
/* La jauge de son, la meme dans le fil et dans l'annotation: elle y etait
   copiee mot pour mot, defauts compris. `poser(n)` pose le volume (0 a 1),
   `lire()` le rend. */
function brancherJauge(barre, coin, poser, lire){
  const piste = barre.querySelector('.ed-voltrack');
  const depuisY = (y) => {
    const r = piste.getBoundingClientRect();
    if (r.height) poser(Math.round((1 - (y - r.top) / r.height) * 50) / 50);
  };
  barre.addEventListener('pointerdown', (ev) => {
    ev.preventDefault();
    barre.setPointerCapture(ev.pointerId);
    barre.classList.add('open');   // reste ouverte tant qu'on glisse, meme en sortant
    depuisY(ev.clientY);
  });
  barre.addEventListener('pointermove', (ev) => { if (barre.hasPointerCapture(ev.pointerId)) depuisY(ev.clientY); });
  ['pointerup', 'pointercancel'].forEach(nom => barre.addEventListener(nom, () => barre.classList.remove('open')));
  // les fleches, tant que la jauge a le focus: sinon elles changent d'edit
  barre.addEventListener('keydown', (ev) => {
    const pas = { ArrowUp: .05, ArrowRight: .05, ArrowDown: -.05, ArrowLeft: -.05, PageUp: .2, PageDown: -.2 }[ev.key];
    const fixe = ev.key === 'Home' ? 0 : ev.key === 'End' ? 1 : null;
    if (pas === undefined && fixe === null) return;
    ev.preventDefault(); ev.stopPropagation();
    poser(fixe !== null ? fixe : lire() + pas);
  });
  // la molette sur le coin du son, sans avoir a viser la jauge
  coin.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    poser(lire() + (ev.deltaY < 0 ? .05 : -.05));
  }, { passive: false });
}
function peindreJauge(barre, n, muet){
  const pc = Math.round(n * 100);
  barre.querySelector('.ed-voltrack i').style.height = (n * 100) + '%';
  barre.querySelector('.ed-volpct').textContent = pc;
  barre.setAttribute('aria-valuenow', pc);
  barre.setAttribute('aria-valuetext', muet ? 'coupé' : pc + ' %');
}
/* Un edit branche sur une balise: l'adresse du fichier en file:// (la
   super-resolution du GPU ne prend pas un blob:), le blob: en repli. */
function edBrancherSource(v, e, s){
  const direct = urlDirecte(e);
  v.dataset.replier = direct ? s.url : '';
  v.src = direct || s.url;
}

/**
 * La boucle des edits, sans l'attribut loop. Avec lui, Chromium (Chrome, Edge,
 * Opera, l'app) rend certains edits muets pour de bon des le deuxieme tour: le
 * son est encore decode, mais plus rien ne sort. Ni loop ni un retour a 0 ne le
 * rendent, seul un rechargement le fait (mesure sur un edit de Mushoku Tensei,
 * le defaut est dans sa piste son). Arrive au bout, on recharge donc la video
 * et on la relance. load() remet la vitesse a 1: on la repose.
 */
function relancerEdit(v){
  const vitesse = v.playbackRate;
  v.load();
  v.playbackRate = vitesse;
  // la relance refusee: la video reste a l'arret, et l'ecran doit le montrer
  v.play().catch(() => v.dispatchEvent(new Event('pause')));
}

/* Ce qu'on a deja regarde reste sur cet appareil, comme la progression: rien
   de tout ca ne part dans le fichier d'accompagnement ni dans le partage.
   1: vu. 2: vu alors qu'il etait permis — il ne sera plus jamais recache,
   meme quand une saison ajoutee repousse la fin de la serie. Ce qu'on a
   devoile expres (bouton Spoilers, « Voir quand meme ») reste a 1. */
let edVusCache = null;
function edVus(){ if (!edVusCache) edVusCache = store.get('edvus', {}) || {}; return edVusCache; }
function edMarquerVu(rel){
  if (!rel) return;
  const v = edVus();
  const n = edCtx && edCtx.permis && edCtx.permis.has(rel) ? 2 : 1;
  if ((+v[rel] || 0) >= n) return;
  v[rel] = n;
  store.set('edvus', v);
}

/* ------------------------------------------------ temps passé devant --
 * Ce qui nourrit l'ordre du fil: pour chaque edit, le nombre de passages, le
 * temps de vidéo réellement lu (voir edDwellAvance: vitesse, pauses, sauts et
 * glissements à part) et sa durée. Une diapo restée devant les yeux sans que
 * la vidéo démarre compte comme une « impression » (edImpression): un peu
 * d'usure, pour qu'un edit zappé avant de démarrer ne revienne pas toujours.
 *
 * Comme la progression et les edits déjà vus, ça reste sur cet appareil. Rien
 * de ce qu'on regarde ne part dans le fichier d'accompagnement ni dans le lien
 * de partage: un invité ne doit pas pouvoir lire ce qui a plu ici.
 */
/* Secondes de media consommees en dessous desquelles un passage ne compte pas.
   Un rejet franc n'est plus dangereux a enregistrer depuis que l'attrait est
   lisse: on ecarte juste les evenements parasites. Plus de plafond ici — une
   mesure en temps de media est bornee par le clip lui-meme. */
const ED_DWELL_MIN = .15;
/* Un ecart de position superieur a ca entre deux rapports de lecture n'est pas
   du visionnage: c'est un saut dans la barre, ou un onglet qu'on a etrangle. */
const ED_SAUT_MAX = 2;
/* La boucle ne vaut un tour complet que si l'on repartait vraiment de la fin.
   Sans ce seuil, reculer dans la barre valait un visionnage entier. */
const ED_FIN_PROCHE = .85;
/* Delai avant d'ecrire les mesures. La table entiere fait 36 Ko; la reecrire a
   chaque diapo, en JSON et en synchrone, saccade le defilement sur telephone —
   precisement l'ecran ou il doit etre lisse. */
const ED_ECRITURE = 5000;
let edStatsCache = null;
let edDwellRel = null,        // l'edit en cours de mesure
    edDwellActif = false,     // la video tourne-t-elle
    edDwellAncre = -1,        // derniere position connue, en secondes de media
    edDwellCumul = 0,         // secondes de media deja consommees
    edDwellMax = 0,           // position la plus avancee atteinte
    edDwellBoucle = false,    // la video a reboucle depuis la fin
    edDwellDepuis = 0,        // l'heure ou la diapo a pris la main (0: onglet cache)
    edDwellPret = false;      // la video avait de quoi demarrer
function edStats(){ if (!edStatsCache) edStatsCache = store.get('edstats', {}) || {}; return edStatsCache; }
/* La table entiere pese 36 Ko. L'ecrire a chaque diapo, en JSON et en
   synchrone, saccade le defilement. On note qu'elle a bouge, et on la pose sur
   le disque quand le fil se calme — ou quand il se ferme, ce qui est le seul
   moment ou la perdre couterait quelque chose. */
let edStatsSale = false, edStatsMinuteur = 0;
function edStatsMarquer(){
  edStatsSale = true;
  clearTimeout(edStatsMinuteur);
  edStatsMinuteur = setTimeout(edStatsEcrire, ED_ECRITURE);
}
/* Un autre onglet a pu ecrire la table depuis (un coeur pose la-bas): on la
   relit et on fusionne avant d'ecrire, au lieu d'ecraser avec notre copie.
   Les mesures: la plus recente (at). Le coeur: la decision la plus recente
   (jt), la regle de fusionnerEdstats et du serveur. Ce que la purge vient de
   jeter ici n'est pas repris de la-bas. */
const edJetes = new Set();
function momentDuCoeur(s){ return s && typeof s === 'object' ? (s.jt || s.j || 0) : 0; }
function edStatsEcrire(){
  clearTimeout(edStatsMinuteur);
  if (!edStatsSale) return;
  edStatsSale = false;
  const mien = edStats(), range = store.get('edstats', {}) || {};
  for (const [rel, r] of Object.entries(range)){
    if (!r || typeof r !== 'object' || edJetes.has(rel)) continue;
    const m = mien[rel];
    if (!m || typeof m !== 'object'){ mien[rel] = r; continue; }
    const coeur = momentDuCoeur(r) > momentDuCoeur(m) ? r : m;
    const j = coeur.j || 0, jt = coeur.jt;
    if ((+r.at || 0) > (+m.at || 0)) Object.assign(m, r);
    m.j = j;
    if (jt) m.jt = jt;
  }
  store.set('edstats', mien);
}
function edStatDe(rel){
  const st = edStats();
  if (!st[rel]) st[rel] = { n:0, t:0, tb:0, c:0, ko:0, j:0, d:0, at:0 };
  const s = st[rel];
  if (s.tb == null) s.tb = 0;
  if (s.c  == null) s.c  = 0;
  if (s.ko == null) s.ko = 0;
  if (s.j  == null) s.j  = 0;
  return s;
}
/* On mesure du media consomme, pas du temps qui passe.
 *
 * Deux versions ont ete fausses avant celle-ci. La premiere partait a la prise
 * de focus, donc le chargement comptait comme de l'attention — un biais
 * correle au poids du fichier, donc a la duree. La seconde chronometrait la
 * lecture a l'horloge murale, en ignorant la vitesse: a 1,5x, un clip regarde
 * en entier ne rapportait que les deux tiers de sa valeur.
 *
 * Additionner les avancees de currentTime regle les deux d'un coup, et aussi
 * le decrochage reseau: ce qui n'a pas ete joue n'est pas compte. Un ecart
 * trop grand entre deux rapports est un saut, pas du visionnage.
 */
function edDwellDebut(e){
  edDwellRel = e ? e.rel : null;
  edDwellActif = false; edDwellAncre = -1;
  edDwellCumul = 0; edDwellMax = 0; edDwellBoucle = false;
  edDwellDepuis = e ? Date.now() : 0; edDwellPret = false;
}
/** La video de la diapo a de quoi demarrer: la zapper est alors un refus. */
function edDwellCharge(){ if (edDwellRel) edDwellPret = true; }
function edDwellMarche(v){
  if (!edDwellRel) return;
  edDwellActif = true;
  edDwellAncre = v && isFinite(v.currentTime) ? v.currentTime : -1;
}
function edDwellArret(){ edDwellActif = false; edDwellAncre = -1; }
/**
 * Un rapport de position. `compte` est faux pendant qu'on glisse dans la
 * barre: on suit alors la position sans rien en conclure, sinon explorer un
 * edit a la barre puis le rejeter s'enregistrait comme un visionnage entier.
 */
function edDwellAvance(v, compte){
  if (!edDwellRel || !v) return;
  const t = isFinite(v.currentTime) ? v.currentTime : 0;
  if (compte === false){ edDwellAncre = edDwellActif ? t : -1; return; }
  if (edDwellActif && edDwellAncre >= 0){
    const pas = t - edDwellAncre;
    if (pas > 0 && pas < ED_SAUT_MAX) edDwellCumul += pas;
  }
  edDwellAncre = edDwellActif ? t : -1;
  // un retour en arriere ne vaut un tour complet que s'il part de la fin
  const d = isFinite(v.duration) ? v.duration : 0;
  if (t + .35 < edDwellMax && d > 0 && edDwellMax >= ED_FIN_PROCHE * d) edDwellBoucle = true;
  if (t > edDwellMax) edDwellMax = t;
}
/* Un fichier qui ne se lit pas a quand meme occupe une place. Sans ce compte,
   il n'accumulerait plus rien — le chronometre ne tourne qu'a la lecture — et
   resterait donc « jamais consomme », donc toujours en tete, indefiniment. */
function edDwellEchec(rel){
  if (!rel) return;
  const s = edStatDe(rel);
  s.ko = Math.round((s.ko + 1) * 100) / 100;
  s.n  = Math.round((s.n + 1) * 1000) / 1000;
  s.at = Date.now();
  edStatsMarquer();
}
/* Une diapo restee devant au moins ED_IMPRESSION sans que la video ait
   vraiment tourne: zappee avant de demarrer. Avant, rien n'etait compte —
   l'edit gardait sa nouveaute entiere et revenait en tete a chaque fois.
   Un peu d'usure (im, dans edUsure); et une demi-observation sans plaisir
   seulement si la video etait prete: un fichier lent n'est pas puni. */
const ED_IMPRESSION = 600;   // ms
function edImpression(rel, pret){
  const s = edStatDe(rel);
  const maintenant = Date.now();
  const gamma = s.at ? Math.pow(.5, (maintenant - s.at) / 86400000 / ED_DEMI_VIE) : 0;
  s.t  = Math.round(s.t  * gamma * 100) / 100;
  s.tb = Math.round(s.tb * gamma * 100) / 100;
  s.c  = Math.round(s.c  * gamma * 1000) / 1000;
  s.n  = Math.round((s.n * gamma + (pret ? .5 : 0)) * 1000) / 1000;
  s.ko = Math.round(s.ko * gamma * 100) / 100;
  s.im = Math.round(((s.im || 0) * gamma + 1) * 1000) / 1000;
  s.at = maintenant;
  edStatsMarquer();
}
function edDwellFin(){
  edDwellArret();
  const rel = edDwellRel, secondes = edDwellCumul;
  const atteint = edDwellMax, boucle = edDwellBoucle;
  const devant = edDwellDepuis ? Date.now() - edDwellDepuis : 0, pret = edDwellPret;
  edDwellRel = null; edDwellCumul = 0; edDwellMax = 0; edDwellBoucle = false;
  edDwellDepuis = 0; edDwellPret = false;
  if (!rel) return;
  if (secondes < ED_DWELL_MIN){
    if (devant >= ED_IMPRESSION) edImpression(rel, pret);
    return;
  }
  const s = edStatDe(rel);
  const maintenant = Date.now();
  // Les compteurs vieillissent avant d'encaisser le passage: l'estimateur
  // suit la derive des gouts au lieu de la moyenner sur l'eternite. Le
  // rapport t/n reste a la meme echelle, seule sa memoire raccourcit.
  const gamma = s.at ? Math.pow(.5, (maintenant - s.at) / 86400000 / ED_DEMI_VIE) : 0;
  // ou l'on s'est arrete, entre 0 et 1. Duree inconnue: on ne prejuge de rien.
  const part = boucle ? 1
             : s.d > 0 ? Math.max(0, Math.min(1, atteint / s.d))
             : ED_NEUTRE;
  s.t  = Math.round((s.t  * gamma + Math.min(secondes, edPlafondPasse(s.d))) * 100) / 100;
  s.tb = Math.round((s.tb * gamma + Math.min(secondes, ED_BRUT_MAX)) * 100) / 100;
  s.c  = Math.round((s.c  * gamma + part) * 1000) / 1000;
  s.n  = Math.round((s.n  * gamma + 1) * 1000) / 1000;
  s.ko = Math.round(s.ko * gamma * 100) / 100;   // une lecture reussie efface l'echec
  if (s.im) s.im = Math.round(s.im * gamma * 1000) / 1000;
  s.at = maintenant;
  edStatsMarquer();
}
/** La durée du clip, connue seulement une fois le fichier ouvert. */
function edDureeEdit(rel, d){
  if (!rel || !(d > 0) || !isFinite(d)) return;
  const s = edStatDe(rel);
  const v = Math.round(d * 100) / 100;
  if (s.d === v) return;
  s.d = v;
  edStatsMarquer();
}
/* Les mesures d'un edit disparu du disque ne servent plus a rien et ne
   s'effacent jamais toutes seules. Mais « absent a l'ouverture du fil » ne
   veut pas dire disparu: un seul dossier glisse dans la page, un disque pas
   branche, un dossier renomme le temps d'un reencodage. Avant, tout ca
   effacait les coeurs de toutes les autres series. Donc:
   - un coeur (pose ou retire: j, jt) ne part jamais, c'est un choix;
   - le reste est note absent, et jete apres ED_PURGE_JOURS d'absence;
   - une bibliotheque plus petite que d'habitude ne juge rien (sauf si elle
     l'est depuis aussi longtemps: la serie a vraiment ete retiree). */
const ED_PURGE_JOURS = 60;
function edPurgerStats(){
  const vivants = new Set();
  for (const a of S.animes) for (const e of a.edits) vivants.add(e.rel);
  if (!vivants.size) return 0;
  const maintenant = Date.now(), delai = ED_PURGE_JOURS * 86400000;
  const series = S.animes.filter(a => a.edits.length).length;
  const avant = store.get('edSeries', null);
  if (avant && series < avant.n && maintenant - (+avant.at || 0) < delai) return 0;
  store.set('edSeries', { n: series, at: maintenant });
  const st = edStats();
  let jetes = 0, bouge = false;
  for (const [rel, s] of Object.entries(st)){
    if (!s || typeof s !== 'object') continue;
    if (vivants.has(rel)){ if (s.abs){ delete s.abs; bouge = true; } continue; }
    if (s.j || s.jt) continue;
    if (!s.abs){ s.abs = maintenant; bouge = true; }
    else if (maintenant - s.abs > delai){ delete st[rel]; edJetes.add(rel); jetes++; }
  }
  if (jetes || bouge) edStatsMarquer();
  return jetes;
}
/** Ce que l'algorithme a besoin de savoir. Le suivi des series (une lecture
    de toute la progression) se calcule une fois par ouverture du fil. */
function edContexte(){
  if (edCtx && edCtx.commences) return { stats: edStats(), commences: edCtx.commences };
  const commences = {};
  const maintenant = Date.now();
  for (const a of S.animes){
    const at = lastWatched(a);
    if (!at) continue;
    // une serie regardee aujourd'hui vaut 1, il y a deux mois 0,5, il y a un an 0,02
    commences[a.key] = Math.pow(.5, (maintenant - at) / 86400000 / ED_SUIVI_DEMI);
  }
  return { stats: edStats(), commences };
}
/** Un fichier qui a echoue trois fois sans jamais se lire n'est plus servi. */
function edCasse(e){
  const s = edStats()[e.rel];
  return !!(s && s.ko >= 3 && !(s.t > 0) && !(s.c > 0));
}
/* Un onglet caché n'est pas un regard: on ferme la mesure et on la rouvre au
   retour, sinon une nuit en arrière-plan ferait passer un edit pour un chef
   d'oeuvre. */
/* La video se met en pause aussi: elle tournait en fond, son compris, et sur
   le lien chaque tour la retelechargeait. Elle repart au retour si elle
   tournait. */
let edRepartir = false;
addEventListener('visibilitychange', () => {
  if (!ED || ED.hidden || !edCtx) return;
  const v = edVideo(edCtx.i);
  if (document.hidden){
    edDwellArret(); edStatsEcrire();
    edDwellDepuis = 0;                       // pas d'« impression » pour une nuit en arriere-plan
    edRepartir = !!(v && !v.paused);
    if (edRepartir) v.pause();
  } else {
    if (edDwellRel) edDwellDepuis = Date.now();
    if (v && edRepartir) v.play().catch(() => {});
    edRepartir = false;
    edRetrier();
  }
});
/* ------------------------------------------- retri du suffixe --------
 * Un seul tirage a l'ouverture fige l'ordre pour toute la session: commencer
 * une oeuvre au troisieme edit laisse les deux cents suivants classes sans le
 * savoir. Recalculer en continu est exclu — reordonner sous le doigt deplace
 * la position de lecture — mais rien ne s'y oppose a un moment ou l'on ne fait
 * defiler rien: retour d'arriere-plan, ou franchissement d'un palier.
 *
 * On ne touche qu'au-dela de la fenetre de chargement, donc a des diapos dont
 * aucune video n'est branchee et qu'aucun oeil ne voit. Les positions ne
 * bougent pas — seul le contenu des diapos change — donc le defilement n'a
 * rien a rattraper, et la video en cours n'est jamais interrompue.
 */
const ED_RETRI_PALIER = 15;
const ED_RETRI_MIN = 8;      // en dessous, la queue est trop courte pour valoir le detour
/* Le palier franchi ne retrie pas sur-le-champ: le calcul tombait en plein
   geste, un a-coup tous les 15 edits sur telephone. Il attend la fin du
   defilement (scrollend), ou un moment calme si le navigateur ne la signale pas. */
let edRetriDu = false, edRetriT = 0;
function edRetrierBientot(){
  edRetriDu = true;
  clearTimeout(edRetriT);
  edRetriT = setTimeout(edRetriSiDu, 1500);
}
function edRetriSiDu(){
  clearTimeout(edRetriT);
  if (edRetriDu && edRetrier() !== false) edRetriDu = false;
}
function edRetrier(){
  // le fil d'un episode est fige: on ne rebat pas sa queue
  if (!edCtx || ED.hidden || edCtx.episode || edCtx.aimes) return;
  if (edCible !== null) return false;        // un saut en cours: ce sera pour la fin du defilement
  /* Au-dela de la place la plus lointaine atteinte, pas de l'edit courant:
     remonter du 20e au 15e puis franchir le palier remplacait les 18e a 20e,
     deja vus — en redescendant, ce n'etait plus le meme fil. */
  const depart = Math.max(edCtx.i, edCtx.iMax || 0) + 3;   // i-1 a i+2 sont charges: on les laisse
  if (depart < 0 || edCtx.list.length - depart < ED_RETRI_MIN) return;
  /* Le tirage porte sur la bibliotheque entiere, pas sur le seul suffixe: les
     moyennes par oeuvre se calculent sur toute la population, sinon une oeuvre
     dont l'essentiel des mesures est deja passe serait mal estimee ici. On ne
     garde ensuite que ce qui appartient a la queue. */
  const aRevoir = new Set(edCtx.list.slice(depart).map(e => e.rel));
  let queue = fileEdits(edCtx.list, edVus(), edContexte()).list
                .filter(e => aRevoir.has(e.rel));
  // depuis une oeuvre, le retri garde les nouveaux debloques devant
  if (edCtx.priorite) queue = prioriserDebloques(queue, filtrerSpoils(queue).place, edCtx.depuis);

  for (let j = 0; j < queue.length; j++){
    const e = queue[j];
    edCtx.list[depart + j] = e;
    const s = edSlides[depart + j];
    if (!s) continue;
    const b = s.querySelector('.ed-cap b'), m = s.querySelector('.ed-meta');
    if (b) b.textContent = e.title;
    if (m) m.textContent = edLegende(e, null);
    const defaut = s.querySelector('.ed-bad');   // il appartenait a l'edit d'avant
    if (defaut) defaut.remove();
  }
}
/* Les diapos, par place: chercher chacune par querySelector dans un rail de
   400 diapos coutait 400 x 400 comparaisons a chaque retri. */
let edSlides = [];
function edSlide(i){ return edCtx ? edSlides[i] || null : null; }
function edVideo(i){ const s = edSlide(i); return s ? s.querySelector('video') : null; }

function openEdits(key){
  const a = S.byKey.get(key);
  if (!a || !a.edits.length) return toast('Aucun edit dans cette série', 'bad');
  edSpoilsVisibles = false;
  edOuvrir(a.edits, a.title, 0, null, true, false, key);
}
/** Le fil de la bibliothèque entière: chaque edit annonce son œuvre en haut. */
function openEditsTous(){
  const edits = S.animes.flatMap(a => a.edits);
  if (!edits.length) return toast('Aucun edit dans la bibliothèque', 'bad');
  edSpoilsVisibles = false;
  edOuvrir(edits, 'Tous les edits', 0);
}
/* ------------------------------------------------ garder sa place -----
 * Chaque ouverture repart du debut, rebattue — c'est voulu. Mais toucher le
 * nom de l'oeuvre, ouvrir les coups de coeur ou « Annoter » n'est pas quitter
 * le fil: au retour (bouton retour, « Tout le fil », fermer l'annotation), on
 * retrouve le meme fil, au meme endroit. Gardé 30 minutes. */
const ED_GARDE = 30 * 60000;
let edGarde = null;
function edGarder(){
  if (!edCtx || !edCtx.list.length) return;
  edGarde = { ctx: Object.assign({}, edCtx, { list: edCtx.list.slice(), i: Math.max(0, edCtx.i) }),
              spoils: edSpoilsVisibles, caches: edCtx.caches || 0, quand: Date.now() };
}
/** Rend le fil garde; faux s'il n'y en a pas (ou plus). */
function edRestaurer(){
  const g = edGarde;
  edGarde = null;
  if (!g || Date.now() - g.quand > ED_GARDE) return false;
  const vivants = new Set(S.animes.flatMap(a => a.edits.map(e => e.rel)));
  const list = g.ctx.list.filter(e => vivants.has(e.rel));
  if (!list.length) return false;
  if (edCtx) edSuspendre();
  edSpoilsVisibles = g.spoils;
  edCtx = Object.assign({}, g.ctx, { list, i: -1 });
  $('#edSpoil').hidden = !!(edCtx.episode || edCtx.aimes);
  peindreEntreeAnnoter();
  ED.hidden = false;
  document.body.style.overflow = 'hidden';
  prendreFocus(ED);
  edRendre(g.caches, Math.min(g.ctx.i, list.length - 1));
  if (edCtx.aimes) $('#edSub').textContent = fmtCount(list.length, 'coup de cœur', 'coups de cœur');
  return true;
}
/* ------------------------------------------------ coups de coeur ------
 * Un edit aime a ete vu: le fil le renvoie donc loin derriere les nouveaux,
 * et le like semblait ne servir qu'a le faire disparaitre. La pastille du
 * haut les rassemble: les coups de coeur de la serie (ou de toute la
 * bibliotheque), du plus recent au plus ancien, sans rien cacher — on les a
 * deja tous vus. Un coeur retire ici laisse l'edit en place jusqu'a la
 * prochaine ouverture: il ne disparait pas sous le doigt. */
function edAimesDe(edits){
  const st = edStats();
  return edits.filter(e => st[e.rel] && st[e.rel].j).sort((x, y) => st[y.rel].j - st[x.rel].j);
}
/** Arrete le fil en cours sans le fermer: on en ouvre un autre a sa place. */
function edSuspendre(){
  edDwellFin();
  edStatsEcrire();
  clearTimeout(edCibleT); edCible = null;
  clearTimeout(edVuT);
  edFree(new Set());
}
function edBasculerAimes(){
  if (!edCtx || edCtx.episode) return;
  if (edCtx.aimes){                          // retour au fil qu'on avait, a sa place
    const serie = edCtx.serie;
    if (edRestaurer()) return;
    edSuspendre();
    if (serie && S.byKey.get(serie)) openEdits(serie); else openEditsTous();
    return;
  }
  const portee = edCtx.tous, serie = edCtx.serie, l = edAimesDe(portee);
  if (!l.length) return toast('Aucun coup de cœur ici pour l’instant : touche le cœur d’un edit', '');
  edGarder();
  edSuspendre();
  const a = serie && S.byKey.get(serie);
  edSpoilsVisibles = true;
  edOuvrir(l, 'Coups de cœur' + (a ? ' · ' + a.title : ''), 0, null, false, true);
  edCtx.aimes = true;
  edCtx.portee = portee;
  if (serie) edCtx.serie = serie;
  $('#edSpoil').hidden = true;
  // sous le nom de l'oeuvre: ou l'on est, puisque le nom change avec l'edit
  $('#edSub').textContent = fmtCount(l.length, 'coup de cœur', 'coups de cœur');
  paintEdAimes();
}
function paintEdAimes(){
  const b = $('#edAimes');
  if (!b) return;
  if (!edCtx || edCtx.episode){ b.hidden = true; return; }
  const n = edAimesDe(edCtx.aimes ? edCtx.portee : edCtx.tous).length;
  b.hidden = !n && !edCtx.aimes;
  b.classList.toggle('on', !!edCtx.aimes);
  b.setAttribute('aria-pressed', edCtx.aimes ? 'true' : 'false');
  // comme la pastille des spoilers: elle dit ce qu'elle fait
  $('#edAimesTxt').textContent = edCtx.aimes ? 'Tout le fil' : String(n);
  b.title = edCtx.aimes ? 'Revenir à tout le fil'
    : 'Revoir ' + fmtCount(n, 'coup de cœur', 'coups de cœur') + (edCtx.serie ? ' de cette série' : '');
  b.setAttribute('aria-label', b.title);
}
/* ------------------------------------------------- sans spoiler -------
 * Un edit montre l'histoire jusqu'a un episode, pose dans l'ecran Annoter.
 * Tant que cet episode n'est pas vu jusqu'au bout, l'edit reste hors du fil.
 * « Vu jusqu'ou » se compte sur la suite principale (les saisons): un film,
 * un OAV, un special regarde ne devoile que les edits ranges sur lui
 * (horsSuite, dans 17-reglages). Un edit pas encore annote compte comme s'il
 * montrait toute la suite principale: il arrive une fois la derniere saison
 * finie. Un edit deja vu alors qu'il etait permis ne se recache jamais (vus
 * a 2). Une oeuvre sans episode n'a rien a gacher. Le bouton en haut a droite
 * les montre tous, le temps d'une ouverture: chaque fil repart protege.
 */
let edSpoilsVisibles = false;
/** Chemin court (sous la serie) -> episode, une table par scan. */
const edParCourt = new WeakMap();
function episodesParCourt(a){
  let m = edParCourt.get(a);
  if (!m){ m = new Map(a.episodes.map(ep => [ep.rel.slice(a.key.length + 1), ep])); edParCourt.set(a, m); }
  return m;
}
function filtrerSpoils(edits){
  const spoils = spoilMap(), series = new Map(), vus = edVus();
  const garder = [], place = new Map();      // edit -> { jusque, vu, ok }: ou il en est, ou on en est
  let caches = 0;
  for (const e of edits){
    const a = S.byKey.get(e.anime);
    if (!a || !a.episodes.length){ garder.push(e); continue; }
    let s = series.get(a.key);
    if (!s){
      const suite = suitePrincipale(a);
      s = { vu: calculerDernierVu(a), fin: suite[suite.length - 1].idx, eps: episodesParCourt(a), films: aUneSuite(a) };
      series.set(a.key, s);
    }
    const v = spoils[e.rel];
    const ep = v && v !== 'aucun' && v !== 'suite' ? s.eps.get(v) : null;
    let jusque, ok;
    if (v === 'aucun'){ jusque = -1; ok = true; }
    // « suite »: plus loin que le dernier episode qu'on a — cache meme la serie finie
    else if (v === 'suite'){ jusque = Infinity; ok = false; }
    else if (ep && s.films && horsSuite(ep)){
      const p = getProgress(ep);             // un film: lui seul le debloque
      jusque = ep.idx; ok = !!(p && p.done);
    } else {
      // pas annote, ou un episode disparu du disque: on suppose toute la suite principale
      jusque = ep ? ep.idx : s.fin;
      ok = jusque <= s.vu;
    }
    if (!ok && +vus[e.rel] === 2) ok = true;
    place.set(e.rel, { jusque, vu: s.vu, ok });
    if (ok) garder.push(e); else caches++;
  }
  return { garder, caches, place };
}
/* Depuis la fiche d'une oeuvre, ce que les episodes vus DEPUIS la derniere
 * ouverture de son fil ont debloque passe devant, du plus avance dans
 * l'histoire au moins avance. Avant, c'etait tout ce qui n'etait pas vu et
 * debloque: une serie finie s'ouvrait toujours sur les edits du dernier
 * episode, puis de l'avant-dernier, dans un ordre presque fige. `depuis`: le
 * dernier episode vu a cette ouverture-la (-1 la premiere fois). Le reste
 * suit l'ordre de l'algorithme, y compris ce que le bouton Spoilers montre en
 * plus: un edit encore verrouille ne passe jamais devant. Le fil de toute la
 * bibliotheque, lui, garde l'algorithme seul. */
function prioriserDebloques(list, place, depuis){
  const vus = edVus(), tete = [], reste = [];
  const seuil = typeof depuis === 'number' ? depuis : -1;
  for (const e of list){
    const p = place.get(e.rel);
    if (p && p.ok && !vus[e.rel] && p.jusque > seuil) tete.push(e); else reste.push(e);
  }
  tete.sort((x, y) => place.get(y.rel).jusque - place.get(x.rel).jusque);
  return tete.concat(reste);
}
function paintEdSpoil(caches){
  const b = $('#edSpoil');
  b.classList.toggle('on', edSpoilsVisibles);
  b.setAttribute('aria-pressed', edSpoilsVisibles ? 'true' : 'false');
  // le bouton dit ce qu'il fait, pas seulement un etat
  $('#edSpoilTxt').textContent = edSpoilsVisibles ? 'Remasquer'
    : caches ? 'Voir ' + fmtCount(caches, 'spoiler', 'spoilers') : 'Sans spoiler';

  b.title = edSpoilsVisibles ? 'Remasquer les edits qui spoilent la suite'
    : caches ? 'Afficher aussi les edits qui spoilent la suite' : 'Aucun edit ne spoile ce que tu as vu';
}
/* Basculer les spoilers ne rebat pas le fil: rebattre placait l'edit a
 * l'ecran n'importe ou dans le nouvel ordre, souvent tout en bas. Ce qui est
 * deja passe et l'edit en cours gardent leur place. Les edits devoiles se
 * melent a la suite seulement; masques, ils sont retires, sans rien remuer —
 * et si l'on etait sur l'un d'eux, on passe au suivant encore permis. */
function edBasculerSpoils(){
  if (!edCtx || edCtx.episode || edCtx.aimes) return;
  edSpoilsVisibles = !edSpoilsVisibles;
  const avant = edCtx.list, i = Math.max(0, edCtx.i), courant = avant[i];
  const tri = filtrerSpoils(edCtx.tous);
  let list;
  if (edSpoilsVisibles){
    const deja = new Set(avant.map(e => e.rel));
    const devoiles = edCtx.tous.filter(e => !deja.has(e.rel));
    let suite = fileEdits(avant.slice(i + 1).concat(devoiles), edVus(), edContexte()).list;
    if (edCtx.priorite) suite = prioriserDebloques(suite, tri.place, edCtx.depuis);
    list = avant.slice(0, i + 1).concat(suite);
  } else {
    const permis = new Set(tri.garder.map(e => e.rel));
    list = avant.filter(e => permis.has(e.rel));
  }
  // la meme place: l'edit en cours, sinon le premier encore la apres lui
  let j = courant ? list.findIndex(e => e.rel === courant.rel) : -1;
  for (let k = i + 1; j < 0 && k < avant.length; k++) j = list.findIndex(e => e.rel === avant[k].rel);
  if (j < 0) j = list.length - 1;
  edDwellFin();
  edStatsEcrire();
  clearTimeout(edCibleT); edCible = null;
  clearTimeout(edVuT);
  edFree(new Set());
  edCtx.list = list; edCtx.i = -1;
  edRendre(edSpoilsVisibles ? 0 : tri.caches, Math.max(0, j));
}
/**
 * Le nom de l'œuvre, en haut à gauche. Dans le fil global il change à chaque
 * edit; un clic ferme le fil et ouvre sa fiche. Tant qu'aucun edit n'a pris la
 * main, c'est le nom du fil qui s'affiche, et il ne mène nulle part.
 */
function edPeindreNom(e){
  const b = $('#edTitle');
  const a = e ? S.byKey.get(e.anime) : null;
  b.textContent = a ? a.title : (edCtx ? edCtx.defaut : '');
  if (a) b.setAttribute('data-anime', a.key); else b.removeAttribute('data-anime');
  // et l'episode qu'il montre, quand il est annote: un clic mene a sa page
  const ep = e ? episodeDeLEdit(e) : null, be = $('#edEp');
  if (!be) return;
  if (ep){
    const t = titreEpisode(ep), nom = nomCourtEpisode(ep);
    be.textContent = nom + (/^Épisode\s/.test(t) || nom.endsWith(t) ? '' : ' — ' + t);
    be.dataset.epPage = ep.rel; be.hidden = false;
  } else { be.hidden = true; delete be.dataset.epPage; }
}
/* ------------------------------------------------ edits et episodes --
 * L'annotation d'un edit (l'ecran Annoter) dit l'episode qu'il montre.
 * On s'en sert dans les deux sens: l'episode d'un edit (affiche sous
 * l'oeuvre dans le fil), et les edits d'un episode (sa page, le clic droit). */
function episodeDeLEdit(e){
  const a = S.byKey.get(e.anime), v = spoilMap()[e.rel];
  if (!a || !v || v === 'aucun' || v === 'suite') return null;
  return a.episodes.find(x => x.rel === a.key + '/' + v) || null;
}
/* Un seul numero partout (fil, annotation, adresse): le rang dans la saison
   (numeroDans, 18-retour) — le fil disait « Film · Ép. 25 », l'annotation
   « Film · Ép. 1 ». Un film sans numero se dit par son titre, sauf si
   l'anti-spoiler le cache. */
function nomCourtEpisode(ep){
  const a = S.byKey.get(ep.anime);
  if (!a) return 'Ép. ' + (ep.ep != null ? ep.ep : ep.idx + 1);
  const saison = a.seasonList.length > 1 ? seasonLabel(ep.seasonKey) + ' · ' : '';
  if (ep.ep == null && horsSuite(ep)){
    const t = titreEpisode(ep);
    if (t && !/^Épisode\s/.test(t)) return saison + t;
  }
  return saison + 'Ép. ' + numeroDans(ep, a);
}
function editsDeLEpisode(ep){
  const a = S.byKey.get(ep.anime);
  if (!a) return [];
  const court = ep.rel.slice(a.key.length + 1), sp = spoilMap();
  return a.edits.filter(x => sp[x.rel] === court);
}
/** Vu jusqu'au bout, lui ou un episode plus loin dans la suite principale: la
    meme regle que filtrerSpoils, ses edits ne gachent plus rien. Un film ne
    se debloque qu'en le voyant. */
function episodeDebloque(ep){
  const a = S.byKey.get(ep.anime);
  if (!a) return true;
  const p = getProgress(ep);
  if (p && p.done) return true;
  if (aUneSuite(a) && horsSuite(ep)) return false;
  return ep.idx <= calculerDernierVu(a);
}
/** Le fil des edits d'un episode; `depuisRel` pour commencer sur l'un d'eux.
    Un episode pas encore vu ne s'ouvre qu'apres un « Voir quand meme »: ses
    edits le racontent, et le fil principal les cache pour cette raison. */
function openEditsEpisode(rel, depuisRel, quandMeme){
  const ep = findEp(rel);
  if (!ep) return;
  const l = editsDeLEpisode(ep);
  if (!l.length) return toast('Aucun edit rangé sur cet épisode', 'bad');
  if (!quandMeme && !episodeDebloque(ep))
    return toastAction('Pas encore vu : ses edits le spoilent', 'Voir quand même',
                       () => openEditsEpisode(rel, depuisRel, true));
  const a = S.byKey.get(ep.anime);
  // un seul episode, choisi expres: ses edits sont tous montres, et le bouton
  // des spoilers n'aurait rien a cacher ni a devoiler — il disparait
  edSpoilsVisibles = true;
  edOuvrir(l, (a ? a.title + ' · ' : '') + nomCourtEpisode(ep), 0, depuisRel || null, false);
  edCtx.episode = true;
  edCtx.epRel = rel;
  $('#edSpoil').hidden = true;
}

/** `serie`: le fil d'une oeuvre, depuis sa fiche — ce qui vient d'etre
    debloque passe devant (prioriserDebloques). */
function edOuvrir(edits, defaut, depart, garderRel, priorite, fige, serie){
  edPurgerStats();
  // un fichier qui ne se lit jamais n'est plus servi (il reste dans « Annoter »)
  const tous = fige ? edits : edits.filter(e => !edCasse(e));
  edCtx = null;                              // edContexte recalcule le suivi des series
  const ctx = edContexte();
  const tri = filtrerSpoils(tous);
  const permis = new Set(tri.garder.map(e => e.rel));
  if (edSpoilsVisibles){ tri.garder = tous; tri.caches = 0; }
  // fige: l'ordre donne est celui du fil (les coups de coeur, du plus recent)
  const file = fige ? { list: tri.garder.slice() } : fileEdits(tri.garder, edVus(), ctx);
  // depuis la fiche: ce que les episodes vus depuis la derniere ouverture ont debloque
  let depuis = -1, tete = 0;
  if (priorite){
    const ouverts = store.get('edouvert', {}) || {};
    const a = serie && S.byKey.get(serie);
    if (a && typeof ouverts[serie] === 'number') depuis = ouverts[serie];
    file.list = prioriserDebloques(file.list, tri.place, depuis);
    const vus = edVus();
    tete = file.list.filter(e => { const p = tri.place.get(e.rel); return p && p.ok && !vus[e.rel] && p.jusque > depuis; }).length;
    if (a){ ouverts[serie] = calculerDernierVu(a); store.set('edouvert', ouverts); }
  }
  edCtx = { list: file.list, i: -1, iMax: 0, defaut, tous, priorite: !!priorite, permis, depuis, tete,
            commences: ctx.commences, caches: tri.caches };
  if (serie) edCtx.serie = serie;            // pour l'adresse: #/edits/la-serie
  $('#edSpoil').hidden = false;
  peindreEntreeAnnoter();                    // l'hote: « Annoter »
  ED.hidden = false;
  document.body.style.overflow = 'hidden';
  prendreFocus(ED);
  const garde = garderRel ? edCtx.list.findIndex(e => e.rel === garderRel) : -1;
  edRendre(tri.caches, garde >= 0 ? garde : depart | 0);
}
/** Dessine le fil de edCtx.list et se place sur la diapo `start`. */
function edRendre(caches, start){
  const vus = edVus();
  const neufs = edCtx.list.filter(e => !vus[e.rel]).length;
  const revus = edCtx.list.length - neufs;
  edCtx.caches = caches;
  paintEdSpoil(caches);
  paintEdAimes();
  edPeindreNom(null);
  // « en tete » seulement pour ce qui vient d'etre debloque (prioriserDebloques)
  const tete = edCtx.priorite && edCtx.tete && !edSpoilsVisibles ? edCtx.tete : 0;
  $('#edSub').textContent = fmtCount(edCtx.list.length, 'edit', 'edits') +
    (!revus ? '' : neufs ? ' · ' + neufs + ' nouveau' + (neufs > 1 ? 'x' : '') : ' · tous déjà vus') +
    (tete ? ' · ' + tete + ' juste débloqué' + (tete > 1 ? 's' : '') + ' en tête' : '');
  if (!edCtx.list.length){
    edSlides = [];
    // tout spoile la suite: le fil s'ouvre quand meme, pour le bouton du haut
    $('#edCount').textContent = '0 / 0';
    $('#edRail').innerHTML = '<section class="ed-slide ed-vide"><div class="ed-bad">' +
      'Ces edits montrent des épisodes que tu n\'as pas encore vus.<br>' +
      'Regarde la suite, ou affiche les spoilers en haut à droite.</div></section>';
    return;
  }
  $('#edHint').hidden = true;
  $('#edProg').style.width = '0';
  $('#edRail').scrollTop = 0;
  $('#edRail').innerHTML = edCtx.list.map((e,i) =>
    '<section class="ed-slide paused" data-i="' + i + '">' +
      '<video playsinline preload="none"></video>' +
      '<div class="ed-play">' + SVG_LIRE + '</div>' +
      '<div class="ed-cap"><b>' + esc(e.title) + '</b>' +
        '<span class="ed-meta">' + esc(edLegende(e, null)) + '</span></div>' +
    '</section>').join('');
  edSlides = Array.from($('#edRail').children);
  paintEdMute();
  paintEdRate();
  paintEdAime(false);
  edGo(Math.max(0, Math.min(edCtx.list.length - 1, start | 0)), false);
  edObserve();
  edAidePremiereFois();
}
/* La premiere fois, on dit comment ca marche: rien ne l'indiquait. Le bouton
   « ? » du dock la rouvre. Les bords de l'ecran changent d'edit (22 % de
   chaque cote): un tap a droite pour mettre en pause passait a l'edit suivant
   sans que rien ne le dise. */
function edAidePremiereFois(){
  if (store.get('edAide', false)) return;
  store.set('edAide', true);
  edMontrerAide();
}
function edMontrerAide(){
  if (ED.querySelector('.ed-aide')) return;
  const doigt = matchMedia('(pointer:coarse)').matches;
  const d = document.createElement('div');
  d.className = 'ed-aide';
  d.setAttribute('role', 'dialog');
  d.setAttribute('aria-label', 'Comment marche le fil');
  d.innerHTML = '<div><span class="fleche" aria-hidden="true">↑</span>' +
    (doigt
      ? '<b>Fais défiler pour l\u2019edit suivant</b>' +
        '<span>Touche le centre pour mettre en pause, un bord pour passer à l\u2019edit d\u2019à côté.</span>' +
        '<span>Le cœur garde un edit dans tes coups de cœur. Le nom en haut ouvre la fiche de l\u2019œuvre.</span>'
      : '<b>Molette, ↑ ↓ ou J K pour changer d\u2019edit</b>' +
        '<span>Clic au centre ou Espace : pause. Clic sur un bord : l\u2019edit d\u2019à côté.</span>' +
        '<span><kbd>A</kbd> j\u2019aime · <kbd>M</kbd> son · <kbd>+</kbd> <kbd>−</kbd> volume · <kbd>Échap</kbd> fermer</span>') +
    '<span class="ed-aide-fin">' + (doigt ? 'Touche pour commencer' : 'Une touche ou un clic pour commencer') + '</span></div>';
  // au doigt, ou a n'importe quelle touche: au clavier, elle restait
  const fermer = (ev) => { ev.preventDefault(); d.remove(); removeEventListener('keydown', fermer, true); };
  d.addEventListener('pointerdown', fermer, { once: true });
  addEventListener('keydown', fermer, true);
  ED.appendChild(d);
}


function closeEdits(){
  edDwellFin();
  edStatsEcrire();
  clearTimeout(edCibleT); edCible = null;
  clearTimeout(edVuT); clearTimeout(edVoisinsT); clearTimeout(edRetriT);
  edRetriDu = false;
  if (edObs){ edObs.disconnect(); edObs = null; }
  edFree(new Set());
  edCtx = null;
  edSlides = [];
  /* Vide et remis en haut AVANT d'etre cache. Chrome garde la position d'un
     element qu'on cache et la lui rend quand il reapparait: le fil suivant,
     rebattu, s'ouvrait ainsi 19 ecrans plus bas, sur « 20 / 40 », la ou
     l'on avait quitte le precedent. */
  const rail = $('#edRail');
  rail.innerHTML = '';
  rail.scrollTop = 0;
  ED.hidden = true;
  $('#edProg').style.width = '0';
  document.body.style.overflow = '';
  rendreFocus();
}
/** Le defilement decide de l'edit courant: la diapo la plus visible gagne. */
function edObserve(){
  const rail = $('#edRail');
  if (edObs) edObs.disconnect();
  edObs = new IntersectionObserver((entrees) => {
    for (const en of entrees){
      /* une diapo qui quitte l'ecran pour de bon: son edit reviendra a son
         debut. Bord contre bord (alignee juste au-dessus de celle a l'ecran),
         elle compte encore comme « visible »: c'est son taux, nul, qui le dit. */
      if (!en.isIntersecting || en.intersectionRatio < .002){ edRembobiner(+en.target.dataset.i); continue; }
      if (en.intersectionRatio < .55) continue;
      // pendant un saut, les diapos traversees ne prennent pas la main:
      // sinon celle du milieu se chargerait et demarrerait pour rien
      if (edCible !== null && +en.target.dataset.i !== edCible) continue;
      edFocus(+en.target.dataset.i);
    }
  }, { root: rail, threshold: [0, .002, .55, .9] });   // .002: prevenu quand il n'en reste rien
  $$('.ed-slide', rail).forEach(el => edObs.observe(el));
}
/** L'edit d'une diapo sortie de l'ecran, remis au debut pour la prochaine fois. */
function edRembobiner(j){
  const v = edVideo(j);
  if (!edCtx || j === edCtx.i || !v || !v.getAttribute('src') || !v.paused || v.currentTime === 0) return;
  v.currentTime = 0;
}
/* Le voisinage qu'on garde branche. Avant: quatre videos en prechargement
   complet a chaque diapo, ~25 Mo d'un coup, un edit de 205 Mo telecharge en
   entier sans qu'on le regarde, et l'edit a l'ecran qui demarrait plus
   lentement. Maintenant: l'edit a l'ecran d'abord; le suivant seulement
   quand il est pret (ou au bout de 4 s); les deux autres en metadonnees; un
   seul voisin en economie de donnees ou en 2G/3G; rien au-dela de 30 Mo. */
const ED_PRECHARGE_MAX = 30 * 1048576;
function edConnexionLente(){
  const c = navigator.connection;
  return !!(c && (c.saveData || /^(slow-2g|2g|3g)$/.test(c.effectiveType || '')));
}
function edVoisins(i){
  const g = new Set([i]);
  for (const j of edConnexionLente() ? [i + 1] : [i + 1, i - 1, i + 2])
    if (j >= 0 && j < edCtx.list.length) g.add(j);
  return g;
}
let edVoisinsT = 0;
function edChargerVoisins(i){
  clearTimeout(edVoisinsT);
  if (!edCtx || edCtx.i !== i) return;
  for (const j of edVoisins(i)){
    if (j === i) continue;
    const e = edCtx.list[j];
    if (!e || e.size > ED_PRECHARGE_MAX) continue;
    edLoad(j, j === i + 1 ? 'auto' : 'metadata');
  }
}
function edFocus(i){
  if (!edCtx || i < 0 || i >= edCtx.list.length || i === edCtx.i) return;
  edDwellFin();                 // on quitte la diapo precedente: son temps est fige
  clearTimeout(edVuT);
  // meme si la video ne demarre pas, rester devant compte comme l'avoir vu
  edVuT = setTimeout(() => {
    const e = edCtx && edCtx.list[edCtx.i];
    if (e) edMarquerVu(e.rel);
  }, ED_ATTENTE_VU);
  edCtx.sens = i < edCtx.i ? -1 : 1;
  edCtx.i = i;
  edCtx.iMax = Math.max(edCtx.iMax || 0, i);
  edDwellDebut(edCtx.list[i]);
  edPeindreNom(edCtx.list[i]);
  paintEdAime(false);
  $('#edCount').textContent = (i + 1) + ' / ' + edCtx.list.length;
  $('#edProg').style.width = '0';
  edFree(edVoisins(i));
  edLoad(i, 'auto');
  const v = edVideo(i);
  if (v && v.readyState >= 4) edChargerVoisins(i);
  else { clearTimeout(edVoisinsT); edVoisinsT = setTimeout(() => edChargerVoisins(i), 4000); }
  if (v && v.readyState >= 2) edDwellCharge();
  edPlay(i);
  // revenu sur un edit deja reconnu illisible: on ne s'y arrete pas
  if (edSlides[i] && edSlides[i].querySelector('.ed-bad:not(.reseau)')) edSauterIllisible(i);
  // un palier franchi: la queue se retrie avec ce qu'on vient d'apprendre, au repos
  if (i > 0 && i % ED_RETRI_PALIER === 0) edRetrierBientot();
}
function edGo(i, doux){
  if (!edCtx) return;
  i = Math.max(0, Math.min(edCtx.list.length - 1, i));
  edCible = i;                                 // seule cette diapo peut prendre la main
  clearTimeout(edCibleT);
  edCibleT = setTimeout(() => { edCible = null; }, doux ? 1200 : 80);
  const el = edSlide(i);
  if (el) el.scrollIntoView({ block:'start', behavior: doux ? 'smooth' : 'auto' });
  edFocus(i);
}
function edStep(d){ if (edCtx) edGo(edCtx.i + d, true); }

async function edLoad(i, mode){
  const v = edVideo(i);
  if (!edCtx || !v) return;
  if (edSrcs.has(i)){
    // deja branche en metadonnees: il devient le suivant, ou l'edit a l'ecran
    if (mode === 'auto' && v.preload !== 'auto') v.preload = 'auto';
    return;
  }
  // un jeton par tentative: si le fil defile vite, la reponse qui revient trop
  // tard se voit ecartee au lieu d'ecraser la source en place
  const jeton = {};
  edSrcs.set(i, jeton);
  const s = await srcOf(edCtx.list[i]);
  if (edSrcs.get(i) !== jeton){ if (s && s.revoke) s.revoke(); return; }
  if (!s || !edCtx || !v.isConnected){ edSrcs.delete(i); if (s && s.revoke) s.revoke(); return; }
  edSrcs.set(i, s);
  v.preload = edCtx.i === i ? 'auto' : (mode || 'metadata');
  // Page en file:// : l'adresse du fichier plutot que le blob:, comme dans le
  // lecteur. Le repli reste arme au cas ou elle serait refusee.
  edBrancherSource(v, edCtx.list[i], s);
  if (edCtx.i === i) edPlay(i);
}
function edFree(garde){
  for (const [j, s] of [...edSrcs]){
    if (garde.has(j)) continue;
    const v = edVideo(j);
    if (v){ v.dataset.replier = ''; v.pause(); v.removeAttribute('src'); v.load(); }
    if (s && s.revoke) s.revoke();
    edSrcs.delete(j);
  }
}
function edPlay(i){
  /* L'edit qu'on quitte se met en pause tout de suite, mais ne revient a son
     debut qu'une fois entierement sorti de l'ecran (edObserve). Le remettre a
     zero pendant le defilement montrait sa premiere image avant d'arriver au
     suivant; une minuterie de 900 ms ne suffisait pas: une molette lente, ou
     l'alignement qui attend la fin du geste, le laissaient plus longtemps a
     l'ecran. */
  for (const [j] of edSrcs){
    if (j === i) continue;
    const v = edVideo(j);
    if (v && !v.paused) v.pause();
  }

  const v = edVideo(i);
  if (!v || !v.getAttribute('src')) return;
  v.muted = edMuted() || edMuetForce;
  edPoserSon(v, edCtx.list[i]);
  v.playbackRate = edRate();
  v.play().catch((err) => {
    /* Seul un refus du navigateur (NotAllowedError: pas encore de geste sur la
       page) demande de repartir muet. Defiler vite, lui, interrompt le play()
       en cours (AbortError): rien a voir avec le son. Les deux etaient
       confondus, et le son se coupait — pour de bon, puisque c'etait retenu. */
    if (!err || err.name !== 'NotAllowedError' || v.muted) return;
    v.muted = true;
    edMuetForce = true;                         // pour ce passage seulement, pas retenu
    paintEdMute();
    $('#edHint').hidden = false;
    v.play().catch(() => {});
  });
}
/* Muet impose par le navigateur: le premier geste sur la page le leve, et le
   son revient sur l'edit en cours si l'on n'avait pas soi-meme coupe le son. */
let edMuetForce = false;
['pointerdown', 'keydown'].forEach(t => addEventListener(t, (ev) => {
  // le haut-parleur gere lui-meme ce cas: sinon on rallumerait ici, et son clic recouperait
  if (!edMuetForce || (ev.target.closest && ev.target.closest('#edMute'))) return;
  edMuetForce = false;
  $('#edHint').hidden = true;
  const v = edCtx && edVideo(edCtx.i);
  if (v && !edMuted()) v.muted = false;
  paintEdMute();
}, true));
function edToggle(){
  if (!edCtx) return;
  const v = edVideo(edCtx.i);
  if (!v || !v.getAttribute('src')) return;
  if (v.paused) v.play().catch(() => {}); else v.pause();
}
/* Aimer un edit agit a trois endroits, sans que rien d'autre ne bouge:
   sur lui — cinq passages parfaits dans son attrait — sur la qualite de sa
   serie, et par la sur la densite de toute la serie dans le fil. */
function edBasculerAime(){
  if (!edCtx) return;
  const e = edCtx.list[edCtx.i];
  if (!e) return;
  const s = edStatDe(e.rel);
  s.j = s.j ? 0 : Date.now();
  s.jt = Date.now();                  // l'heure de la decision: la fusion du compte la suit
  edStatsMarquer();
  edCoeurPartir(e, s);
  paintEdAime(true);
  paintEdAimes();
  toast(s.j ? 'Ajouté à tes coups de cœur' : 'Retiré de tes coups de cœur', s.j ? 'ok' : '');
}
/* Les coups de coeur de l'hote suivent d'Opera a l'app et au lien: ils vont
   aussi dans le bibliotheque.json de la serie (« coeurs_edits », lu par les
   trois), par la fiche chez soi, par le partage depuis le lien. Un invite
   garde les siens dans son navigateur et son compte, comme avant. */
function edCoeurPartir(e, s){
  if (S.shared){
    if (!S.estHote) return;
    const court = e.rel.slice(e.anime.length + 1);
    fetch('__coeur', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ serie: e.anime, edit: court, j: s.j || 0, jt: s.jt }) }).catch(() => {});
  } else if (S.canWrite) saveSidecar(e.anime);
}
function paintEdAime(anime){
  const b = $('#edJaime');
  if (!b) return;
  const e = edCtx && edCtx.list[edCtx.i];
  const on = !!(e && edAime(e.rel));
  b.innerHTML = on ? SVG_COEUR_PLEIN : SVG_COEUR;
  b.classList.toggle('on', on);
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  b.setAttribute('aria-label', on ? 'Retirer des coups de cœur' : "J'aime cet edit");
  if (anime && on){                      // le rebond, seulement quand on vient d'aimer
    b.classList.remove('bat');
    void b.offsetWidth;
    b.classList.add('bat');
  }
}
function paintEdMute(){
  const muet = edMuted() || edMuetForce || edVolume() === 0;
  const b = $('#edMute');
  b.innerHTML = muet ? SVG_MUET : SVG_SON;
  b.setAttribute('aria-label', muet ? 'Activer le son' : 'Couper le son');
  peindreJauge($('#edVolBar'), edVolume(), muet);
  $('.ed-side .ed-volwrap').classList.toggle('muet', muet);
}

$('#edClose').addEventListener('click', closeEdits);
$('#edSpoil').addEventListener('click', edBasculerSpoils);
$('#edAimes').addEventListener('click', edBasculerAimes);

$('#edJaime').addEventListener('click', edBasculerAime);
$('#edMute').addEventListener('click', () => {
  $('#edHint').hidden = true;
  if (edMuetForce) edMuetForce = false;          // muet impose: ce clic rallume, il ne coupe pas
  // la jauge tout en bas: rallumer rend le dernier volume, au lieu de basculer un muet invisible
  else if (edVolume() === 0){ store.set('edMute', false); edPoserVolume(edVolumeAvant()); }
  else store.set('edMute', !edMuted());
  paintEdMute();
  const v = edCtx ? edVideo(edCtx.i) : null;
  if (v){ v.muted = edMuted(); if (v.paused) v.play().catch(() => {}); }
});
/* Poser un volume rallume le son: on ne monte pas le niveau d'une video muette
   en esperant l'entendre. */
function edPoserVolume(n){
  n = Math.max(0, Math.min(1, n));
  store.set('edVol', n);
  if (n > 0) store.set('edVolAvant', n);
  if (n > 0 && edMuted()) store.set('edMute', false);
  paintEdMute();
  $('#edHint').hidden = true;
  const v = edCtx ? edVideo(edCtx.i) : null;
  if (v){ v.muted = edMuted(); edPoserSon(v, edCtx.list[edCtx.i]); }
}
// le haut de la jauge vaut 1, le bas 0 (brancherJauge: glisser, clavier, molette)
brancherJauge($('#edVolBar'), $('.ed-side .ed-volwrap'), edPoserVolume, edVolume);
// un navigateur qui ne regle pas le volume, sans Web Audio: la jauge mentirait
if (!VOLUME_REGLABLE && !(window.AudioContext || window.webkitAudioContext)) $('#edVolBar').hidden = true;
$('#edRate').addEventListener('click', () => {
  store.set('edRate', ED_RATES[(ED_RATES.indexOf(edRate()) + 1) % ED_RATES.length]);
  paintEdRate();
  const v = edCtx ? edVideo(edCtx.i) : null;
  if (v) v.playbackRate = edRate();
});
/* Les bords font passer au suivant ou au precedent, comme dans les scans;
   le milieu met en pause. Meme decoupe que le lecteur de pages, a 22 %. */
/* On se deplace dans l'edit courant a la souris comme au doigt. La capture du
   pointeur permet de sortir de la barre en glissant sans perdre la main. */
let edScrub = null;
function edSeek(clientX){
  const v = edCtx ? edVideo(edCtx.i) : null;
  if (!v || !isFinite(v.duration) || v.duration <= 0) return;
  const r = $('#edProgBar').getBoundingClientRect();
  const x = r.width ? Math.max(0, Math.min(1, (clientX - r.left) / r.width)) : 0;
  v.currentTime = x * v.duration;
  $('#edProg').style.width = (x * 100).toFixed(2) + '%';
}
$('#edProgBar').addEventListener('pointerdown', (ev) => {
  ev.preventDefault();
  edScrub = ev.pointerId;
  $('#edProgBar').classList.add('grab');
  try { $('#edProgBar').setPointerCapture(ev.pointerId); } catch(e){}
  edSeek(ev.clientX);
});
$('#edProgBar').addEventListener('pointermove', (ev) => { if (edScrub !== null) edSeek(ev.clientX); });
const edScrubFin = () => {
  if (edScrub === null) return;
  try { $('#edProgBar').releasePointerCapture(edScrub); } catch(e){}
  edScrub = null;
  $('#edProgBar').classList.remove('grab');
};
$('#edProgBar').addEventListener('pointerup', edScrubFin);
$('#edProgBar').addEventListener('pointercancel', edScrubFin);

// le defilement fini, le fil redevient libre de suivre le pouce — et le retri peut passer
$('#edRail').addEventListener('scrollend', () => { clearTimeout(edCibleT); edCible = null; edRetriSiDu(); });
$('#edRail').addEventListener('click', (ev) => {
  const action = clickAction(ev.clientX / innerWidth, 'ltr');
  if ((action === 'next' || action === 'prev') && !store.get('edBordVu', false)){
    store.set('edBordVu', true);
    toast('Un bord de l’écran passe à l’edit d’à côté ; le centre met en pause');
  }
  if (action === 'next')      edStep(1);
  else if (action === 'prev') edStep(-1);
  else                        edToggle();
});
// les evenements media ne remontent pas: on les attrape a la descente
$('#edRail').addEventListener('timeupdate', (ev) => {
  if (!edCtx || ev.target !== edVideo(edCtx.i)) return;
  edDwellAvance(ev.target, edScrub === null);  // pendant qu'on glisse, on suit sans conclure
  if (edScrub !== null) return;                // et c'est le doigt qui mene l'affichage
  const d = ev.target.duration;
  $('#edProg').style.width = (d > 0 ? (ev.target.currentTime / d * 100).toFixed(2) : 0) + '%';
  // un coup d'oeil au debut suffit: sinon le fil resert toujours les memes
  const seuil = edSeuilVu(d);
  if (seuil !== null && ev.target.currentTime >= seuil){
    const e = edCtx.list[edCtx.i];
    if (e) edMarquerVu(e.rel);
  }
}, true);
// au bout, l'edit au premier plan repart (relancerEdit: la boucle qui garde le son)
$('#edRail').addEventListener('ended', (ev) => {
  const s = ev.target.closest('.ed-slide');
  if (edCtx && s && +s.dataset.i === edCtx.i) relancerEdit(ev.target);
}, true);
['play','pause'].forEach(nom => $('#edRail').addEventListener(nom, (ev) => {
  const s = ev.target.closest('.ed-slide');
  // arrive au bout, la video s'arrete un instant avant de repartir: pas de bouton lecture qui clignote
  if (s && !(nom === 'pause' && ev.target.ended)) s.classList.toggle('paused', nom === 'pause');
  if (nom === 'play'){
    ev.target.playbackRate = edRate();
    // edToggle et la barre d'espace demarrent la video sans passer par edPlay
    edPoserSon(ev.target, edCtx && s ? edCtx.list[+s.dataset.i] : null);
  }
  // le chronometre ne suit que la diapo au premier plan: edPlay met les
  // voisines en pause, et leur evenement ne doit pas arreter la mesure
  if (edCtx && s && +s.dataset.i === edCtx.i){
    if (nom === 'play') edDwellMarche(ev.target); else edDwellArret();
  }
}, true));
/* Un fichier qui ne se lit pas: on le dit, et l'on passe tout seul au
   suivant au bout de 1,5 s (dans le sens ou l'on allait) — on retombait sur
   un ecran noir. Apres trois echecs sans jamais s'etre lu, il n'est plus
   servi (edCasse); l'ecran Annoter le liste, a convertir. */
function edSauterIllisible(i){
  setTimeout(() => {
    const s = edSlide(i);
    if (!edCtx || edCtx.i !== i || !s || !s.querySelector('.ed-bad:not(.reseau)')) return;
    // au bout du fil, il n'y a plus de suivant: on repart dans l'autre sens
    const d = edCtx.sens || 1;
    edStep(i + d < 0 || i + d >= edCtx.list.length ? -d : d);
  }, 1500);
}
function edIllisible(s){
  if (!s) return;
  const i = +s.dataset.i;
  if (s.querySelector('.ed-bad')){              // deja dit: on y revient, on repart
    if (edCtx && edCtx.i === i) edSauterIllisible(i);
    return;
  }
  const e = edCtx && edCtx.list[i];
  const v = s.querySelector('video');
  // une coupure reseau n'est pas un fichier illisible: on ne le compte pas contre l'edit
  const reseau = !navigator.onLine || (v && v.error && v.error.code === 2);
  if (e && !reseau) edDwellEchec(e.rel);
  s.insertAdjacentHTML('beforeend', reseau
    ? '<div class="ed-bad reseau">Connexion perdue<br>L\u2019edit reprendra tout seul au retour du réseau</div>'
    : '<div class="ed-bad">Ce fichier ne se lit pas dans le navigateur' + (e ? '<br>' + esc(e.name) : '') +
      '<br><small>On passe au suivant…</small></div>');
  if (edCtx && edCtx.i === i){
    edChargerVoisins(i);
    if (!reseau) edSauterIllisible(i);
  }
}
/* Le reseau revient: les diapos tombees en panne de reseau se rechargent, et
   l'edit en cours repart. Un fichier illisible le reste: son message reste,
   et il n'est pas recompte une fois de plus. */
addEventListener('online', () => {
  if (!edCtx || ED.hidden || edCtx.i < 0) return;
  $$('.ed-bad.reseau', $('#edRail')).forEach(el => el.remove());
  edFree(new Set());
  edLoad(edCtx.i, 'auto');
  clearTimeout(edVoisinsT); edVoisinsT = setTimeout(() => edChargerVoisins(edCtx && edCtx.i), 1500);
  edPlay(edCtx.i);
});
/* L'edit a l'ecran attend le reseau (le lien, en 4G): une roue au milieu,
   apres 400 ms pour ne pas clignoter a chaque petit trou. */
let edAttenteT = 0;
$('#edRail').addEventListener('waiting', (ev) => {
  if (!edCtx || ev.target !== edVideo(edCtx.i)) return;
  clearTimeout(edAttenteT);
  const s = ev.target.closest('.ed-slide');
  edAttenteT = setTimeout(() => { if (s && !ev.target.paused) s.classList.add('attend'); }, 400);
}, true);
['playing', 'canplay', 'pause', 'emptied', 'error'].forEach(t => $('#edRail').addEventListener(t, (ev) => {
  const s = ev.target.closest && ev.target.closest('.ed-slide');
  if (!s) return;
  if (edCtx && ev.target === edVideo(edCtx.i)) clearTimeout(edAttenteT);
  s.classList.remove('attend');
}, true));
// l'edit a l'ecran est pret: le suivant peut se charger, et le zapper devient un refus
$('#edRail').addEventListener('canplaythrough', (ev) => {
  if (edCtx && ev.target === edVideo(edCtx.i)) edChargerVoisins(edCtx.i);
}, true);
$('#edRail').addEventListener('loadeddata', (ev) => {
  if (edCtx && ev.target === edVideo(edCtx.i)) edDwellCharge();
}, true);

$('#edRail').addEventListener('error', (ev) => {
  const v = ev.target;
  const s = v.closest && v.closest('.ed-slide');
  if (v.dataset && v.dataset.replier){   // l'adresse directe n'a pas pris: on reprend par le blob:
    const u = v.dataset.replier; v.dataset.replier = '';
    v.src = u; v.load();
    if (s && edCtx && +s.dataset.i === edCtx.i) edPlay(edCtx.i);
    return;
  }
  edIllisible(s);
}, true);
$('#edRail').addEventListener('loadedmetadata', (ev) => {
  const s = ev.target.closest('.ed-slide');
  if (!s) return;
  // un codec que la machine ne sait pas decoder « charge » sans jamais donner
  // d'image: aucune largeur annoncee. Autant le dire plutot que montrer du noir.
  if (!ev.target.videoWidth || !ev.target.videoHeight) return edIllisible(s);
  const e = edCtx && edCtx.list[+s.dataset.i];
  if (e) edDureeEdit(e.rel, ev.target.duration);
  const m = s.querySelector('.ed-meta');
  if (e && m) m.textContent = edLegende(e, ev.target);
}, true);

rendreFocusApresClic(ED);
$('#edAideBtn').addEventListener('click', (ev) => { ev.stopPropagation(); edMontrerAide(); });
addEventListener('keydown', (ev) => {
  if (ED.hidden || ev.ctrlKey || ev.metaKey || ev.altKey || ev.target.matches('input,textarea,select')) return;
  if (ev.key === ' ' && ev.target.closest('button,[role=slider]')) return;
  if (ev.key === '?'){ ev.preventDefault(); edMontrerAide(); return; }

  const k = ev.key.toLowerCase();
  if (ev.key === 'ArrowDown' || ev.key === 'ArrowRight' || k === 'j'){ ev.preventDefault(); edStep(1); }
  else if (ev.key === 'ArrowUp' || ev.key === 'ArrowLeft' || k === 'k'){ ev.preventDefault(); edStep(-1); }
  else if (k === ' '){ ev.preventDefault(); edToggle(); }
  else if (k === 'm'){ $('#edMute').click(); }
  // le volume au clavier, comme dans l'annotation (les fleches changent d'edit ici)
  else if (ev.key === '+' || ev.key === '=' || ev.code === 'NumpadAdd'){ ev.preventDefault(); edPoserVolume(edVolume() + .05); }
  else if (ev.key === '-' || ev.key === '_' || ev.code === 'NumpadSubtract'){ ev.preventDefault(); edPoserVolume(edVolume() - .05); }
  else if (k === 'a'){ ev.preventDefault(); edBasculerAime(); }
  else if (k === 'escape'){ closeEdits(); }
});
