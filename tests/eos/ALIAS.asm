; SDX FOPEN reads accept legacy path separators and case folds.
FOPEN    smb 'FOPEN'
FGETC    smb 'FGETC'
FCLOSE   smb 'FCLOSE'
FILE_P   smb 'FILE_P'
PUTC     smb 'PUTC'

mode     equ $0778
scan     equ $0779
EOL      equ $9B

        blk reloc main
start   lda #4
        sta mode
        lda #0
        sta scan
        ldx #0
        jsr spec
        jsr read_one
        ldx #2
        jsr spec
        jsr read_one
        ldx #4
        jsr spec
        jsr read_one
        lda #EOL
        jsr PUTC
        rts

spec    lda specs,x
        sta FILE_P
        lda specs+1,x
        sta FILE_P+1
        rts

read_one jsr FOPEN
        jsr FGETC
        jsr PUTC
        jsr FCLOSE
        rts

literal dta c'Regular.Txt',EOL
n_exact dta c'D1:Literal>File.Txt',EOL
nested  dta c'D1:SUB>FILE.TXT',EOL
specs   dta a(literal,n_exact,nested)

        blk update address
        blk update symbols
