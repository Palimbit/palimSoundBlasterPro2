; SPDX-License-Identifier: GPL-3.0-or-later
; Own DOS diagnostic for the integrated220h DSP. No firmware bytes.
; NASM -f bin;8086 instructions only. Run while audio is idle.
cpu 8086
bits 16
org 100h

start:
    push cs
    pop ds
    cld
    mov si,81h
    xor cx,cx
    mov cl,[80h]
.spaces:
    jcxz .run
    lodsb
    dec cx
    cmp al,' '
    je .spaces
    cmp al,'/'
    jne usage_error
    or cx,cx
    jz usage_error
    lodsb
    dec cx
    cmp al,'?'
    je help
    and al,0dfh
    cmp al,'C'
    je .creative
    cmp al,'A'
    jne usage_error
    mov byte [expected_minor],1
    jmp short .tail
.creative:
    mov byte [expected_minor],2
.tail:
    jcxz .run
    lodsb
    dec cx
    cmp al,' '
    je .tail
    jmp usage_error
.run:
    mov dx,banner
    call print
    call reset_dsp
    jc reset_error
    call version
    jc io_error
    mov dx,version_text
    call print
    mov al,[major]
    call hexbyte
    mov dl,'.'
    call character
    mov al,[minor]
    call hexbyte
    mov dx,newline
    call print
    call check_version
    jc version_error
    xor bx,bx
.echo:
    mov al,0e0h
    call dsp_write
    jc io_error
    mov al,bl
    call dsp_write
    jc io_error
    call dsp_read
    jc io_error
    mov ah,bl
    not ah
    cmp al,ah
    jne echo_error
    inc bl
    jnz .echo
    call reset_dsp
    jc reset_error
    call version
    jc io_error
    call check_version
    jc version_error
    mov dx,passed
    call print
    mov ax,4c00h
    int 21h

version:
    mov al,0e1h
    call dsp_write
    jc .done
    call dsp_read
    jc .done
    mov [major],al
    call dsp_read
    jc .done
    mov [minor],al
.done:
    ret

check_version:
    cmp byte [major],2
    jne .bad
    mov al,[minor]
    cmp byte [expected_minor],0ffh
    jne .strict
    cmp al,1
    je .ok
    cmp al,2
    je .ok
    jmp short .bad
.strict:
    cmp al,[expected_minor]
    jne .bad
.ok:
    clc
    ret
.bad:
    stc
    ret

reset_dsp:
    mov dx,226h
    mov al,1
    out dx,al
    mov cx,256
.delay:
    loop .delay
    xor al,al
    out dx,al
    call dsp_read
    jc .done
    cmp al,0aah
    jne .bad
    clc
.done:
    ret
.bad:
    stc
    ret

dsp_write:
    push bx
    push cx
    push dx
    mov bl,al
    mov dx,22ch
    mov cx,0ffffh
.wait:
    in al,dx
    test al,80h
    jz .ready
    loop .wait
    stc
    jmp short .done
.ready:
    mov al,bl
    out dx,al
    clc
.done:
    pop dx
    pop cx
    pop bx
    ret

dsp_read:
    push cx
    push dx
    mov dx,22eh
    mov cx,0ffffh
.wait:
    in al,dx
    test al,80h
    jnz .ready
    loop .wait
    stc
    jmp short .done
.ready:
    mov dx,22ah
    in al,dx
    clc
.done:
    pop dx
    pop cx
    ret

print:
    mov ah,9
    int 21h
    ret
character:
    push ax
    mov ah,2
    int 21h
    pop ax
    ret
hexbyte:
    push ax
    push bx
    push cx
    push dx
    mov bl,al
    mov cl,4
    shr al,cl
    call .nibble
    mov al,bl
    and al,0fh
    call .nibble
    pop dx
    pop cx
    pop bx
    pop ax
    ret
.nibble:
    add al,'0'
    cmp al,'9'
    jbe .emit
    add al,7
.emit:
    mov dl,al
    call character
    ret

reset_error:
    mov dx,reset_text
    mov bl,1
    jmp short fail
usage_error:
    mov dx,usage
    mov bl,2
    jmp short fail
io_error:
    mov dx,io_text
    mov bl,3
    jmp short fail
version_error:
    mov dx,bad_version
    mov bl,4
    jmp short fail
echo_error:
    mov dx,bad_echo
    mov bl,5
fail:
    call print
    mov ah,4ch
    mov al,bl
    int 21h
help:
    mov dx,usage
    call print
    mov ax,4c00h
    int 21h

expected_minor db 0ffh
major db 0
minor db 0
banner db 'SBPROBE 0.1 - DSP at 220h',13,10,'$'
version_text db 'DSP version (hex): $'
newline db 13,10,'$'
passed db 'PASS: reset, version, 256 echoes, warm reset',13,10,'$'
usage db 'Usage: SBPROBE [/C | /A | /?]',13,10
      db '/C=Creative 2.02, /A=Anchor 2.01. Default accepts both.',13,10,'$'
reset_text db 'FAIL: reset response missing or not AA',13,10,'$'
io_text db 'FAIL: bounded DSP I/O timeout',13,10,'$'
bad_version db 'FAIL: unexpected firmware version',13,10,'$'
bad_echo db 'FAIL: echo mismatch',13,10,'$'
